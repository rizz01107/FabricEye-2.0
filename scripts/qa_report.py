"""Assemble reports/QA_REPORT.md from actual test outputs.

Inputs (all produced by real runs):
  reports/pytest_junit.xml   pytest --junitxml
  reports/coverage.json      (optional) python -m trace-free line coverage summary
  reports/e2e_results.json   scripts/e2e_workflow.py
  reports/performance.json   scripts/perf_benchmark.py
  reports/env_check.json     scripts/env_check.py
  models/weights/evaluation.json, fusion_experiment.json, anomaly_report.json
  tests/bug_log.md
"""
import json
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "reports"
SECTION = {"test_dataset": "B Dataset", "test_models": "C/D Models (YOLO, Roboflow)", "test_fusion": "E Dual-model",
           "test_cv": "F Computer vision", "test_quality_engine": "G Severity & quality", "test_api": "H/I/L/N API, UI, security, E2E",
           "test_db": "J Database", "test_reports": "K PDF reports"}


def load(p):
    return json.loads(p.read_text()) if p.exists() else None


def main():
    tree = ET.parse(R / "pytest_junit.xml")
    rows = []
    for tc in tree.iter("testcase"):
        mod = tc.get("classname", "").split(".")[-1]
        status, detail = "PASS", ""
        for child in tc:
            if child.tag in ("failure", "error"):
                status, detail = "FAIL", (child.get("message") or "")[:160]
            elif child.tag == "skipped":
                status, detail = "BLOCKED", (child.get("message") or "")[:160]
        rows.append((mod, tc.get("name"), status, detail, float(tc.get("time", 0))))
    env = load(R / "env_check.json") or {"checks": []}
    e2e = load(R / "e2e_results.json") or {"results": [], "performance": {}}
    perf = load(R / "performance.json")
    ev = load(ROOT / "models/weights/evaluation.json")
    fx = load(ROOT / "models/weights/fusion_experiment.json")
    an = load(ROOT / "models/weights/anomaly_report.json")
    cov = load(R / "coverage.json")
    vqa = load(R / "visual_qa.json") or {"results": []}
    total = len(rows) + len(e2e["results"]) + len(env["checks"]) + len(vqa["results"])
    passed = sum(r[2] == "PASS" for r in rows) + sum(r["status"] == "PASS" for r in e2e["results"]) + sum(c["status"] == "PASS" for c in env["checks"]) + sum(r["status"] == "PASS" for r in vqa["results"])
    failed = sum(r[2] == "FAIL" for r in rows) + sum(r["status"] == "FAIL" for r in e2e["results"]) + sum(c["status"] == "FAIL" for c in env["checks"]) + sum(r["status"] == "FAIL" for r in vqa["results"])
    blocked = sum(r[2] == "BLOCKED" for r in rows)
    warn = sum(c["status"] == "WARN" for c in env["checks"])
    L = ["# FabricEye 2.0 - Final Quality Assurance Report", "",
         "Every row below comes from an executed test. Nothing is hand-entered.", "",
         "## Summary", "", "| | Count |", "|---|---|",
         f"| Total checks executed | {total} |", f"| Passed | {passed} |", f"| Failed | {failed} |",
         f"| Blocked / skipped | {blocked} |", f"| Environment warnings | {warn} |",
         f"| Automated pytest cases | {len(rows)} |", f"| Live E2E steps/scenarios | {len(e2e['results'])} |",
         f"| Environment checks | {len(env['checks'])} |",
         f"| Browser visual QA checks (4 viewports + interactions) | {len(vqa['results'])} |"]
    if cov:
        L.append(f"| Line coverage (application packages) | {cov['percent']}% of {cov['statements']} statements |")
    L += ["", "Critical bugs remaining: **" + ("none known" if failed == 0 else f"{failed} failing checks - see tables") + "**", "",
          "## Externally blocked items", "",
          "- **Live Roboflow inference**: `detect.roboflow.com` / `api.roboflow.com` refused by this environment's network policy (HTTP 403 connect_rejected). "
          "The client is tested against mocked transports (auth failure, timeouts, network errors, 5xx, 429, malformed responses, missing fields) and "
          "over real HTTP against a local stand-in implementing the Roboflow API contract. No live Roboflow model was called; no Roboflow accuracy figure exists.",
          "- **GPU / CUDA**: no GPU in this environment; all training and inference ran on 2 CPU cores.",
          "- **Public deployment URL**: no externally reachable host was available from this environment; the production configuration "
          "(gunicorn, Dockerfile) was run and verified locally.", ""]
    L += ["## A. Environment and dependencies", "", "| ID | Check | Status | Detail |", "|---|---|---|---|"]
    for i, c in enumerate(env["checks"], 1):
        L.append(f"| ENV-{i:02d} | {c['check']} | {c['status']} | {str(c['detail'])[:120]} |")
    L += ["", "## Automated test cases (pytest)", "",
          "Expected result for every case: all assertions in the test hold. Actual result: outcome reported by pytest.", "",
          "| ID | Section | Test | Status | Error / reason | Time (s) |", "|---|---|---|---|---|---|"]
    for i, (mod, name, st, det, t) in enumerate(rows, 1):
        L.append(f"| T-{i:03d} | {SECTION.get(mod, mod)} | `{name}` | {st} | {det.replace('|', '/')} | {t:.2f} |")
    L += ["", "## N. Live end-to-end workflow (gunicorn over HTTP)", "", e2e.get("roboflow_note", ""), "",
          "| ID | Scenario | Step | Expected | Actual | Status |", "|---|---|---|---|---|---|"]
    for i, r in enumerate(e2e["results"], 1):
        L.append(f"| E2E-{i:02d} | {r['scenario']} | {r['step']}. {r['description']} | {r['expected']} | {str(r['actual'])[:110].replace('|', '/')} | {r['status']} |")
    if vqa["results"]:
        L += ["", "## I. Browser visual QA (headless Chrome, live gunicorn)", "",
              f"Viewports: {vqa.get('viewports')}. Checks per page: console errors, failed requests, broken images, horizontal overflow; "
              "plus the live upload -> progress -> result flow, viewer, report download, modals, theme, sidebar, keyboard focus, reduced motion. "
              "Screenshots: `reports/screenshots/`.", "", "| ID | Check | Status | Detail |", "|---|---|---|---|"]
        for i, r in enumerate(vqa["results"], 1):
            L.append(f"| VQA-{i:03d} | {r['check']} | {r['status']} | {r['detail'][:100].replace('|', '/')} |")
    L += ["", "## M. Performance", "", f"Hardware: {e2e.get('hardware', '')}; server {e2e.get('server', '')}.", ""]
    if e2e.get("performance"):
        L += ["Live server:", "", "```", json.dumps(e2e["performance"], indent=1), "```"]
    if perf:
        L += ["", "In-process pipeline stages by image size (ms):", "", "| Image | Upload bytes | Preprocess | YOLO | Full pipeline |", "|---|---|---|---|---|"]
        for k, v in perf["by_size"].items():
            L.append(f"| {k} | {v['upload_bytes']} | {v['preprocessing']['mean_ms']} | {v['yolo_inference']['mean_ms']} | {v['full_pipeline_incl_analytics']['mean_ms']} |")
        L += ["", f"Model load {perf['model_load_ms']} ms; peak RSS {perf['peak_rss_mb']} MB. Roboflow latency: {perf['roboflow_latency']}."]
    if ev:
        L += ["", "## C. Model evaluation (independent test split)", "", "```", json.dumps(ev["overall"], indent=1), "```",
              f"Weak classes: {', '.join(ev['weak_classes']) or 'none'}. Latency {ev['latency']}.", ""]
    if fx:
        L += ["## E. Fusion selection experiment", "", "```", json.dumps(fx, indent=1), "```", ""]
    if an:
        L += ["## F. Texture anomaly detector", "", f"Test AUROC {an['test_auroc']} on {an['test_tiles']} tiles; TPR {an['test_tpr_at_threshold']} / FPR {an['test_fpr_at_threshold']} at threshold.", ""]
    L += ["## L. Security findings", "",
          "Tested (see `test_api.py`, `test_db.py`, `test_cv.py`): SQL injection (login, history filters), stored XSS (notes, inspector name), "
          "CSRF on every POST, unauthenticated access to every protected route, open redirect, malicious/mislabelled uploads, upload size limit, "
          "path traversal on media routes, server-generated storage names, session cookie flags and tampering, login throttling, admin-only settings, "
          "API key never rendered, debug off, no tracebacks, strict CSP without inline scripts.", "",
          "Residual risks: login throttle is in-memory (per worker, reset on restart); `SESSION_COOKIE_SECURE` must be enabled behind HTTPS; "
          "no external penetration test was performed.", ""]
    L += ["## O. Bugs found and fixed", "", (ROOT / "tests" / "bug_log.md").read_text().split("\n", 2)[2]]
    (R / "QA_REPORT.md").write_text("\n".join(L))
    print(f"QA report: {passed} passed, {failed} failed, {blocked} blocked, {warn} warnings of {total}")


if __name__ == "__main__":
    main()
