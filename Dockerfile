FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai \
    KHORGOS_CLOUD_MODE=1 \
    KHORGOS_EDITION=cn \
    KHORGOS_HOST=0.0.0.0 \
    KHORGOS_PORT=18620 \
    KHORGOS_DATA_DIR=/app/data

WORKDIR /app

# Use Tencent Cloud PyPI mirror for ultra-fast builds on Tencent Cloud CVM/Lighthouse
COPY requirements-server.txt ./
RUN pip install --no-cache-dir -i https://mirrors.cloud.tencent.com/pypi/simple -r requirements-server.txt

COPY app ./app
COPY server_cloud.py ./

RUN mkdir -p /app/data/exports

EXPOSE 18620

HEALTHCHECK --interval=30s --timeout=6s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:18620/api/health', timeout=4)" || exit 1

CMD ["python", "server_cloud.py"]
