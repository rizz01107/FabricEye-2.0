FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home --uid 1000 fabriceye
WORKDIR /app

COPY requirements.txt .
# CPU-only torch keeps the image small; use the default index for CUDA hosts
RUN pip install --index-url https://download.pytorch.org/whl/cpu torch torchvision && pip install -r requirements.txt

COPY --chown=fabriceye:fabriceye . .
RUN mkdir -p /data/storage && chown -R fabriceye:fabriceye /data
USER fabriceye

ENV FABRICEYE_DB=/data/fabriceye.db FABRICEYE_STORAGE=/data/storage FABRICEYE_SECURE_COOKIES=true
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/health')"
CMD ["gunicorn", "-c", "gunicorn.conf.py", "app:create_app()"]
