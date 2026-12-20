FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /srv/vulnarena
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --no-create-home --uid 10001 paper && mkdir -p /data /run/lab && chown 10001:101 /data /run/lab && chmod 0750 /data /run/lab
COPY shop shop
USER 10001:101
CMD ["gunicorn","--workers=1","--threads=3","--bind=unix:/run/lab/shop.sock","--umask=7","--worker-tmp-dir=/tmp","shop:create_app()"]
