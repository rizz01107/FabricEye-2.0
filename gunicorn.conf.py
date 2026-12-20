# Production server: gunicorn -c gunicorn.conf.py "app:create_app()"
import os

bind = os.getenv("FABRICEYE_BIND", "0.0.0.0:8000")
# Inference is CPU-heavy and each worker loads its own model copy (~200 MB RSS):
# keep workers low and use threads for I/O (Roboflow calls, file serving).
workers = int(os.getenv("FABRICEYE_WORKERS", "2"))
threads = int(os.getenv("FABRICEYE_THREADS", "4"))
timeout = 180
graceful_timeout = 30
max_requests = 500
max_requests_jitter = 50
accesslog = "-"
errorlog = "-"
loglevel = os.getenv("FABRICEYE_LOG_LEVEL", "info").lower()
limit_request_line = 8190
