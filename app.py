"""FabricEye 2.0 - Flask application.

    flask --app app init-db
    flask --app app create-user --admin
    flask --app app run            (development)
    gunicorn -c gunicorn.conf.py "app:create_app()"   (production)
"""
import json
import logging
import logging.handlers
import os
import re
import threading
import time
from collections import defaultdict, deque
from datetime import date
from functools import wraps

import click
from flask import (Flask, abort, flash, g, jsonify, redirect, render_template, request, send_file, session,
                   url_for)
from flask_wtf.csrf import CSRFError, CSRFProtect

from config import BASE_DIR, Config
from database.db import connect, migrate, transaction
from database.repositories.repos import (DatasetMetadataRepository, InspectionRepository, ModelVersionRepository,
                                         SettingsRepository, UserRepository)
from models.model_registry import ModelRegistry
from services.analytics_service import AnalyticsService
from services.image_service import ImageService
from services.inspection_service import FABRIC_TYPES, DuplicateInspection, InspectionService
from services.report_service import ReportService
from services.job_service import JobRepository, start_job
from ai_engine.preprocessing import ImageValidationError

csrf = CSRFProtect()
FIELD_RE = re.compile(r"^[A-Za-z0-9 ._/\-#]{1,64}$")


class LoginThrottle:
    """In-memory failed-login limiter (per username and per client IP)."""

    def __init__(self, max_failures=5, window_s=900):
        self.max, self.window = max_failures, window_s
        self.fail = defaultdict(deque)
        self.lock = threading.Lock()

    def blocked(self, *keys):
        now = time.time()
        with self.lock:
            for k in keys:
                q = self.fail[k]
                while q and now - q[0] > self.window:
                    q.popleft()
                if len(q) >= self.max:
                    return True
        return False

    def record(self, *keys):
        with self.lock:
            for k in keys:
                self.fail[k].append(time.time())

    def reset(self, *keys):
        with self.lock:
            for k in keys:
                self.fail.pop(k, None)


def setup_faulthandler():
    """`kill -USR2 <worker pid>` writes every thread's stack to logs/threads-<pid>.log (diagnostics)."""
    import faulthandler
    import signal as _signal
    try:
        log_dir = BASE_DIR / "logs"
        log_dir.mkdir(exist_ok=True)
        f = open(log_dir / f"threads-{os.getpid()}.log", "w")
        faulthandler.register(_signal.SIGUSR2, file=f, all_threads=True)
    except (AttributeError, ValueError, OSError):
        pass  # not supported on this platform / not main thread


def setup_logging(app):
    fmt = logging.Formatter('{"ts":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":%(message)r}')
    log_dir = BASE_DIR / "logs"
    log_dir.mkdir(exist_ok=True)
    fh = logging.handlers.RotatingFileHandler(log_dir / "fabriceye.log", maxBytes=5_000_000, backupCount=5)
    fh.setFormatter(fmt)
    root = logging.getLogger()
    root.setLevel(app.config["LOG_LEVEL"])
    if not any(isinstance(h, logging.handlers.RotatingFileHandler) for h in root.handlers):
        root.addHandler(fh)


def viewer_data(insp):
    """Data for the detection viewer: saved images and saved model predictions only."""
    dets = {"fused": [], "roboflow": [], "yolo": []}
    for d in insp["detections"]:
        key = "fused" if d["kind"] == "fused" else d["model_source"]
        if key in dets:
            dets[key].append({"class_name": d["class_name"], "confidence": d["confidence"], "x1": d["x1"], "y1": d["y1"],
                              "x2": d["x2"], "y2": d["y2"], "severity": d.get("severity"), "match": d.get("match_status"),
                              "source": key})
    media = lambda rel: url_for("media", rel=rel) if rel else None
    return {"width": insp["image_width"], "height": insp["image_height"], "detections": dets,
            "status": {"roboflow": insp["roboflow_status"], "yolo": insp["yolo_status"]},
            "images": {"original": media(insp["original_path"]), "heatmap": media(insp["heatmap_path"]),
                       "annotated_fused": media(insp["annotated_path"])}}


def training_rows():
    p = BASE_DIR / "training" / "runs" / "fabriceye_yolo11n" / "results.csv"
    if not p.exists():
        return []
    import csv
    out = []
    for r in csv.DictReader(p.open()):
        r = {k.strip(): v for k, v in r.items()}
        out.append({"epoch": int(float(r["epoch"])), "map50": float(r["metrics/mAP50(B)"]), "map": float(r["metrics/mAP50-95(B)"]),
                    "p": float(r["metrics/precision(B)"]), "r": float(r["metrics/recall(B)"]),
                    "tbox": float(r["train/box_loss"]), "vbox": float(r["val/box_loss"]),
                    "tcls": float(r["train/cls_loss"]), "vcls": float(r["val/cls_loss"])})
    return out


def asset_inventory():
    p = BASE_DIR / "frontend" / "static" / "assets" / "inventory.json"
    return json.loads(p.read_text()) if p.exists() else []


def create_app(overrides=None, registry=None):
    app = Flask(__name__, template_folder=str(BASE_DIR / "frontend" / "templates"),
                static_folder=str(BASE_DIR / "frontend" / "static"))
    app.config.from_object(Config)
    if overrides:
        app.config.update(overrides)
    cfg = type("Cfg", (), {k: app.config[k] for k in app.config if k.isupper()})
    for k in dir(Config):
        if k.isupper() and not hasattr(cfg, k):
            setattr(cfg, k, getattr(Config, k))
    setup_logging(app)
    setup_faulthandler()
    log = logging.getLogger("fabriceye")
    if not app.config.get("SECRET_KEY_FROM_ENV") and not app.config["TESTING"]:
        log.warning("FABRICEYE_SECRET_KEY not set: using a random key; sessions reset on restart")
    if app.config["DEBUG"]:
        log.warning("DEBUG mode is ON - never use in production")
    csrf.init_app(app)
    app.extensions["registry"] = registry or ModelRegistry(cfg)
    app.extensions["images"] = ImageService(app.config["STORAGE_DIR"])
    app.extensions["throttle"] = LoginThrottle()
    app.extensions["cfg"] = cfg
    conn = connect(app.config["DATABASE_PATH"])
    migrate(conn)
    conn.close()

    def db():
        if "db" not in g:
            g.db = connect(app.config["DATABASE_PATH"])
        return g.db

    app.db = db

    @app.teardown_appcontext
    def close_db(exc):
        c = g.pop("db", None)
        if c is not None:
            c.close()

    @app.after_request
    def security_headers(resp):
        resp.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data: blob:; style-src 'self'; "
                                                   "script-src 'self'; font-src 'self'; object-src 'none'; "
                                                   "base-uri 'self'; form-action 'self'; frame-ancestors 'none'")
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "same-origin"
        resp.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if request.endpoint not in ("static",):
            resp.headers["Cache-Control"] = "no-store"
        resp.headers.pop("Server", None)
        return resp

    # ---------------- auth helpers
    def current_user():
        uid = session.get("uid")
        if not uid:
            return None
        if "user" not in g:
            g.user = UserRepository(db()).get(uid)
        return g.user if g.user and g.user["is_active"] else None

    def login_required(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            if not current_user():
                if request.path.startswith("/api/"):
                    return jsonify(error="authentication required"), 401
                return redirect(url_for("login", next=request.path))
            return fn(*a, **kw)
        return wrapper

    def admin_required(fn):
        @wraps(fn)
        @login_required
        def wrapper(*a, **kw):
            if current_user()["role"] != "admin":
                abort(403)
            return fn(*a, **kw)
        return wrapper

    @app.context_processor
    def inject():
        reg = app.extensions["registry"]
        return {"current_user": current_user(), "fabric_types": FABRIC_TYPES,
                "model_status": {"yolo_trained": reg.yolo_trained(), "roboflow_configured": reg.roboflow.configured}}

    @app.template_filter("tojson_pretty")
    def tojson_pretty(v):
        return json.dumps(v, indent=2, default=str)

    def settings():
        s = SettingsRepository(db())
        return {"default_px_per_mm": s.get("default_px_per_mm", None), "fusion_method": s.get("fusion_method", cfg.FUSION_METHOD)}

    # ---------------- routes: auth
    @app.route("/login", methods=["GET", "POST"])
    def login():
        if current_user():
            return redirect(url_for("index"))
        error = None
        if request.method == "POST":
            username = request.form.get("username", "")[:64]
            ip = request.remote_addr or "?"
            th = app.extensions["throttle"]
            if th.blocked(f"u:{username.lower()}", f"ip:{ip}"):
                error = "Too many failed attempts. Try again in 15 minutes."
            else:
                u = UserRepository(db()).authenticate(username, request.form.get("password", ""))
                if u:
                    th.reset(f"u:{username.lower()}")
                    session.clear()
                    session.permanent = True
                    session["uid"] = u["id"]
                    log.info(json.dumps({"event": "login", "user": u["username"]}))
                    nxt = request.args.get("next", "")
                    return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else url_for("index"))
                th.record(f"u:{username.lower()}", f"ip:{ip}")
                log.info(json.dumps({"event": "login_failed", "user": username}))
                error = "Invalid username or password."
        return render_template("login.html", error=error, gallery=asset_inventory()), (401 if error else 200)

    @app.route("/logout", methods=["POST"])
    def logout():
        session.clear()
        return redirect(url_for("login"))

    # ---------------- dashboard
    @app.route("/")
    @login_required
    def index():
        reg = app.extensions["registry"]
        data = AnalyticsService(db()).dashboard()
        gallery = [a for a in asset_inventory() if a["category"] == "defects"][:6]
        return render_template("index.html", data=data, models=reg.status(), gallery=gallery)

    # ---------------- inspection
    def validate_form(f):
        errors = {}
        out = {}
        for key, label, req in (("lot_number", "Lot number", True), ("roll_number", "Roll number", True),
                                ("production_batch", "Production batch", False)):
            v = (f.get(key) or "").strip()
            if req and not v:
                errors[key] = f"{label} is required."
            elif v and not FIELD_RE.match(v):
                errors[key] = f"{label} may contain letters, digits, space and . _ / - # (max 64)."
            out[key] = v or None
        for key, label, n in (("inspector_name", "Inspector name", 80), ("fabric_composition", "Fabric composition", 120),
                              ("fabric_color", "Fabric colour", 40)):
            v = (f.get(key) or "").strip()
            if key == "inspector_name" and not v:
                errors[key] = "Inspector name is required."
            if len(v) > n:
                errors[key] = f"{label} is too long (max {n})."
            out[key] = v or None
        ft = f.get("fabric_type", "")
        if ft not in FABRIC_TYPES:
            errors["fabric_type"] = "Select a fabric type."
        out["fabric_type"] = ft
        d = f.get("inspection_date", "")
        try:
            dd = date.fromisoformat(d)
            if dd > date.today():
                errors["inspection_date"] = "Inspection date cannot be in the future."
            out["inspection_date"] = dd.isoformat()
        except ValueError:
            errors["inspection_date"] = "Enter a valid date (YYYY-MM-DD)."
        notes = (f.get("notes") or "").strip()
        if len(notes) > 2000:
            errors["notes"] = "Notes are limited to 2000 characters."
        out["notes"] = notes or None
        ppm = (f.get("px_per_mm") or "").strip()
        out["px_per_mm"] = None
        if ppm:
            try:
                out["px_per_mm"] = float(ppm)
                if not 0.01 <= out["px_per_mm"] <= 1000:
                    raise ValueError
            except ValueError:
                errors["px_per_mm"] = "Scale must be a number between 0.01 and 1000 px/mm."
        return out, errors

    @app.route("/inspection/new", methods=["GET", "POST"])
    @login_required
    def inspection_new():
        reg = app.extensions["registry"]
        st = settings()
        form = {"inspection_date": date.today().isoformat(), "inspector_name": current_user()["full_name"] or current_user()["username"],
                "fabric_type": "general", "px_per_mm": st["default_px_per_mm"] or ""}
        errors = {}
        if request.method == "POST":
            form = request.form.to_dict()
            clean, errors = validate_form(request.form)
            file = request.files.get("fabric_image")
            if not file or not file.filename:
                errors["fabric_image"] = "Choose a fabric image."
            if not errors:
                data = file.read()
                try:
                    iid = InspectionService(db(), reg, app.extensions["images"], cfg).run(
                        clean, os.path.basename(file.filename), data, current_user(), clean["px_per_mm"], st["fusion_method"])
                    return redirect(url_for("results", inspection_id=iid))
                except ImageValidationError as e:
                    errors["fabric_image"] = str(e)
                except DuplicateInspection as e:
                    flash("This exact image was already inspected for this roll; showing the existing result.", "warning")
                    return redirect(url_for("results", inspection_id=e.existing_id))
                except ValueError as e:
                    errors["roll_number"] = str(e)
                except Exception:
                    log.exception("inspection failed")
                    flash("The inspection failed due to an internal error. It has been recorded as failed.", "danger")
            status = 400 if errors else 200
        else:
            status = 200
        return render_template("inspection.html", mode="form", form=form, errors=errors, models=reg.status()), status

    def load_inspection(inspection_id):
        insp = InspectionRepository(db()).get(inspection_id)
        if not insp:
            abort(404)
        return insp

    @app.route("/inspections/<int:inspection_id>")
    @login_required
    def results(inspection_id):
        insp = load_inspection(inspection_id)
        return render_template("results.html", insp=insp, q=insp["quality"],
                               a=(insp["quality"] or {}).get("analysis") or {},
                               vdata=viewer_data(insp) if insp["status"] == "completed" else None)

    @app.route("/inspections/<int:inspection_id>/inspect")
    @login_required
    def inspection_view(inspection_id):
        insp = load_inspection(inspection_id)
        return render_template("inspection.html", mode="view", insp=insp,
                               a=(insp["quality"] or {}).get("analysis") or {}, models=app.extensions["registry"].status(),
                               vdata=viewer_data(insp) if insp["status"] == "completed" else None)

    @app.route("/inspections/<int:inspection_id>/review", methods=["POST"])
    @login_required
    def resolve_review(inspection_id):
        insp = load_inspection(inspection_id)
        if insp["decision"] != "REVIEW":
            abort(400)
        outcome = request.form.get("outcome")
        if outcome not in ("PASS", "REJECT"):
            abort(400)
        note = (request.form.get("review_note") or "").strip()[:500]
        with transaction(db()):
            InspectionRepository(db()).update(inspection_id, review_resolved=1,
                                              notes=((insp["notes"] or "") + f"\n[Review by {current_user()['username']}: {outcome}] {note}").strip())
        flash(f"Review recorded: {outcome}. The automatic decision remains REVIEW in the audit record.", "success")
        return redirect(url_for("results", inspection_id=inspection_id))

    @app.route("/inspections/<int:inspection_id>/report", methods=["POST"])
    @login_required
    def generate_report(inspection_id):
        load_inspection(inspection_id)
        rid, rel = ReportService(db(), app.extensions["images"], app.extensions["registry"]).generate(inspection_id, current_user()["id"])
        return redirect(url_for("download_report", report_id=rid))

    @app.route("/reports/<int:report_id>")
    @login_required
    def download_report(report_id):
        r = db().execute("SELECT r.*, i.inspection_code FROM reports r JOIN inspections i ON i.id=r.inspection_id WHERE r.id=?", (report_id,)).fetchone()
        if not r:
            abort(404)
        p = app.extensions["images"].resolve(r["path"])
        if not p.exists():
            abort(404)
        return send_file(p, mimetype="application/pdf", as_attachment=True, download_name=f"{r['inspection_code']}.pdf")

    @app.route("/media/<path:rel>")
    @login_required
    def media(rel):
        if not re.fullmatch(r"(originals|annotated|heatmaps)/[0-9a-f]{32}\.(jpg|jpeg|png|bmp|tif|tiff)", rel):
            abort(404)
        try:
            p = app.extensions["images"].resolve(rel)
        except PermissionError:
            abort(404)
        if not p.exists():
            abort(404)
        return send_file(p)

    # ---------------- history / analytics / models / settings
    @app.route("/history")
    @login_required
    def history():
        page = max(1, request.args.get("page", 1, type=int))
        f = {k: request.args.get(k, "")[:64] for k in ("q", "decision", "fabric_type", "date_from", "date_to")}
        rows, total = InspectionRepository(db()).history(**f, limit=25, offset=(page - 1) * 25)
        return render_template("history.html", rows=rows, total=total, page=page, pages=max(1, -(-total // 25)), f=f)

    @app.route("/analytics")
    @login_required
    def analytics():
        days = request.args.get("days", 90, type=int)
        days = days if days in (7, 30, 90, 365) else 90
        return render_template("analytics.html", data=AnalyticsService(db()).full(days), days=days)

    @app.route("/model-performance")
    @login_required
    def model_performance():
        reg = app.extensions["registry"]
        ds = DatasetMetadataRepository(db()).latest()
        meta_dir = BASE_DIR / "datasets" / "metadata"
        split = json.loads((meta_dir / "split_report.json").read_text()) if (meta_dir / "split_report.json").exists() else None
        fx_path = cfg.YOLO_WEIGHTS.parent / "fusion_experiment.json"
        fusion = json.loads(fx_path.read_text()) if fx_path.exists() else None
        return render_template("model_performance.html", models=reg.status(), versions=ModelVersionRepository(db()).list(),
                               runtime=AnalyticsService(db()).r.model_runtime(), split=split, dataset=ds,
                               training=training_rows(), fusion=fusion)

    @app.route("/settings", methods=["GET", "POST"])
    @login_required
    def settings_page():
        reg = app.extensions["registry"]
        s = SettingsRepository(db())
        if request.method == "POST":
            if current_user()["role"] != "admin":
                abort(403)
            action = request.form.get("action")
            if action == "inspection":
                ppm = request.form.get("default_px_per_mm", "").strip()
                fm = request.form.get("fusion_method", "wbf")
                try:
                    ppm_v = float(ppm) if ppm else None
                    if ppm_v is not None and not 0.01 <= ppm_v <= 1000:
                        raise ValueError
                except ValueError:
                    flash("Scale must be between 0.01 and 1000 px/mm.", "danger")
                    return redirect(url_for("settings_page"))
                if fm not in ("wbf", "nms", "confidence"):
                    abort(400)
                with transaction(db()):
                    s.set("default_px_per_mm", ppm_v)
                    s.set("fusion_method", fm)
                flash("Inspection settings saved.", "success")
            elif action == "profile":
                prof_path = cfg.QUALITY_PROFILES
                doc = json.loads(prof_path.read_text())
                name = request.form.get("profile")
                if name not in doc["profiles"]:
                    abort(400)
                try:
                    p = doc["profiles"][name]
                    pass_qi, reject_qi = float(request.form["pass_qi"]), float(request.form["reject_qi"])
                    area = float(request.form["max_defect_area_fraction"])
                    if not (0 <= reject_qi < pass_qi <= 100 and 0 < area <= 1):
                        raise ValueError
                    p.update(pass_qi=pass_qi, reject_qi=reject_qi, max_defect_area_fraction=area,
                             reject_on_critical=request.form.get("reject_on_critical") == "on")
                except (KeyError, ValueError):
                    flash("Invalid thresholds: need 0 <= reject QI < pass QI <= 100 and 0 < area <= 1.", "danger")
                    return redirect(url_for("settings_page"))
                tmp = prof_path.with_suffix(".tmp")
                tmp.write_text(json.dumps(doc, indent=2))
                tmp.replace(prof_path)
                reg._pipeline = None  # reload engines with new thresholds
                log.info(json.dumps({"event": "profile_updated", "profile": name, "by": current_user()["username"]}))
                flash(f"Profile '{name}' updated.", "success")
            elif action == "user":
                try:
                    with transaction(db()):
                        UserRepository(db()).create(request.form["new_username"].strip(), request.form["new_password"],
                                                    request.form.get("new_full_name", "").strip(),
                                                    "admin" if request.form.get("new_role") == "admin" else "inspector")
                    flash("User created.", "success")
                except (ValueError, KeyError) as e:
                    flash(str(e) or "Invalid user data.", "danger")
                except Exception as e:
                    if "UNIQUE" in str(e):
                        flash("Username already exists.", "danger")
                    else:
                        raise
            else:
                abort(400)
            return redirect(url_for("settings_page"))
        profiles = json.loads(cfg.QUALITY_PROFILES.read_text())
        return render_template("settings.html", st=settings(), models=reg.status(), profiles=profiles,
                               users=UserRepository(db()).list() if current_user()["role"] == "admin" else [])

    @app.route("/favicon.ico")
    def favicon():
        return redirect(url_for("static", filename="images/favicon.svg"), code=301)

    # ---------------- JSON API
    @app.route("/api/health")
    def health():
        reg = app.extensions["registry"].status()
        try:
            db().execute("SELECT 1")
            db_ok = True
        except Exception:
            db_ok = False
        return jsonify(status="ok" if db_ok else "degraded", database=db_ok,
                       yolo_trained=reg["yolo"]["trained"], roboflow_configured=reg["roboflow"]["configured"])

    @app.route("/api/inspections", methods=["POST"])
    @login_required
    def api_start_inspection():
        """Start an inspection job; progress is reported by /api/jobs/<id> from real stage boundaries."""
        clean, errors = validate_form(request.form)
        file = request.files.get("fabric_image")
        if not file or not file.filename:
            errors["fabric_image"] = "Choose a fabric image."
        if errors:
            return jsonify(errors=errors), 400
        data = file.read()
        st = settings()
        reg = app.extensions["registry"]
        jid = start_job(app.config["DATABASE_PATH"],
                        lambda conn: InspectionService(conn, reg, app.extensions["images"], cfg),
                        clean, os.path.basename(file.filename), data, dict(current_user()),
                        clean["px_per_mm"], st["fusion_method"])
        return jsonify(job_id=jid, status_url=url_for("api_job", job_id=jid)), 202

    @app.route("/api/jobs/<job_id>")
    @login_required
    def api_job(job_id):
        if not re.fullmatch(r"[0-9a-f]{32}", job_id):
            abort(404)
        job = JobRepository(db()).get(job_id)
        if not job or (job["user_id"] != current_user()["id"] and current_user()["role"] != "admin"):
            abort(404)
        done = sum(s["state"] in ("done", "skipped", "failed") for s in job["stages"])
        return jsonify(status=job["status"], stages=job["stages"], error=job["error"], duplicate=bool(job["duplicate"]),
                       inspection_id=job["inspection_id"], completed_stages=done, total_stages=len(job["stages"]),
                       results_url=url_for("results", inspection_id=job["inspection_id"]) if job["inspection_id"] else None)

    @app.route("/api/inspections/<int:inspection_id>")
    @login_required
    def api_inspection(inspection_id):
        insp = load_inspection(inspection_id)
        return jsonify(insp)

    # ---------------- errors
    @app.errorhandler(CSRFError)
    def csrf_error(e):
        return render_template("error.html", code=400, message="Your form session expired or was invalid. Please try again."), 400

    @app.errorhandler(413)
    def too_large(e):
        mb = app.config["MAX_CONTENT_LENGTH"] // (1024 * 1024)
        return render_template("error.html", code=413, message=f"The uploaded file exceeds the {mb} MB limit."), 413

    @app.errorhandler(403)
    def forbidden(e):
        return render_template("error.html", code=403, message="You do not have permission for this action."), 403

    @app.errorhandler(404)
    def not_found(e):
        if request.path.startswith("/api/"):
            return jsonify(error="not found"), 404
        return render_template("error.html", code=404, message="Page or record not found."), 404

    @app.errorhandler(400)
    def bad_request(e):
        return render_template("error.html", code=400, message="Invalid request."), 400

    @app.errorhandler(500)
    def server_error(e):
        return render_template("error.html", code=500, message="Internal error. The event was logged."), 500

    # ---------------- CLI
    @app.cli.command("init-db")
    def init_db():
        c = connect(app.config["DATABASE_PATH"])
        v = migrate(c)
        sync_metadata(c)
        click.echo(f"database ready at schema v{v}: {app.config['DATABASE_PATH']}")

    @app.cli.command("create-user")
    @click.option("--username", prompt=True)
    @click.option("--full-name", default="")
    @click.option("--admin", is_flag=True)
    @click.password_option()
    def create_user(username, full_name, admin, password):
        c = connect(app.config["DATABASE_PATH"])
        UserRepository(c).create(username, password, full_name, "admin" if admin else "inspector")
        click.echo(f"created {'admin' if admin else 'inspector'} {username}")

    def sync_metadata(c):
        meta = BASE_DIR / "datasets" / "metadata"
        if (meta / "split_report.json").exists():
            md = json.loads((app.extensions["registry"].cfg.YOLO_METADATA).read_text()) if app.extensions["registry"].cfg.YOLO_METADATA.exists() else {}
            summary = {"split": json.loads((meta / "split_report.json").read_text()),
                       "preprocess": json.loads((meta / "preprocess_summary.json").read_text())}
            DatasetMetadataRepository(c).upsert(md.get("dataset_version", "unversioned"), summary)

    with app.app_context():
        try:
            sync_metadata(db())
        except Exception:
            log.exception("dataset metadata sync failed")
    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000)
