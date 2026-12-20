# Deployment

## Requirements
- Linux host, Python 3.11+ (tested on 3.13), 2+ CPU cores, 4 GB RAM (each gunicorn worker holds a model copy, ~0.5-1 GB RSS).
- HTTPS reverse proxy (nginx, Caddy, a cloud load balancer). The app itself speaks plain HTTP.
- Outbound HTTPS to your Roboflow inference endpoint if Model A is used.

## Option 1: Docker
```bash
docker build -t fabriceye:2.0 .
docker run -d --name fabriceye -p 8000:8000 -v fabriceye-data:/data \
  -e FABRICEYE_SECRET_KEY=$(python3 -c "import secrets;print(secrets.token_hex(32))") \
  -e ROBOFLOW_API_KEY=... -e ROBOFLOW_MODEL_ID=... -e ROBOFLOW_MODEL_VERSION=... \
  fabriceye:2.0
docker exec -it fabriceye flask --app app create-user --admin
```
The Dockerfile was written but **not built in the development environment** (no Docker daemon there).

## Option 2: systemd + gunicorn (verified in the development environment)
```bash
sudo useradd --system --home /opt/fabriceye fabriceye
sudo -u fabriceye git clone <repo> /opt/fabriceye && cd /opt/fabriceye
sudo -u fabriceye python3 -m venv .venv && sudo -u fabriceye .venv/bin/pip install -r requirements.txt
sudo -u fabriceye cp .env.example .env   # fill in; chmod 600 .env
sudo -u fabriceye .venv/bin/flask --app app init-db
sudo -u fabriceye .venv/bin/flask --app app create-user --admin
```
`/etc/systemd/system/fabriceye.service`:
```ini
[Unit]
Description=FabricEye 2.0
After=network.target
[Service]
User=fabriceye
WorkingDirectory=/opt/fabriceye
EnvironmentFile=/opt/fabriceye/.env
ExecStart=/opt/fabriceye/.venv/bin/gunicorn -c gunicorn.conf.py "app:create_app()"
Restart=on-failure
[Install]
WantedBy=multi-user.target
```

## Production checklist
- [ ] `FABRICEYE_SECRET_KEY` set (otherwise sessions reset on every restart and differ per worker)
- [ ] `FABRICEYE_DEBUG=false`, `FABRICEYE_SECURE_COOKIES=true` behind HTTPS
- [ ] `.env` mode 600, never committed (it is in `.gitignore`)
- [ ] Persistent volume for `FABRICEYE_DB` and `FABRICEYE_STORAGE`; back both up together
- [ ] `models/weights/best.pt` + `model_metadata.json` deployed together (the app verifies the SHA-256 and refuses mismatched weights)
- [ ] Decision limits reviewed and calibrated for your fabrics (Settings > Fabric acceptance profiles)
- [ ] `/api/health` wired to your monitoring; `logs/fabriceye.log` collected (JSON lines, rotated)
- [ ] Rerun `python -m training.fusion_experiment` once Roboflow is configured
- [ ] Optionally replace the in-memory login throttle with a shared store if running several hosts

## Scaling notes
SQLite (WAL mode) suits a single host with a few concurrent inspectors. For multiple hosts, move to
PostgreSQL behind the same repository layer (`database/repositories/repos.py`) and object storage for images.
