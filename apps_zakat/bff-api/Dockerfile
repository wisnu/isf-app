FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
RUN pip install --no-cache-dir .
COPY . .
# IP klien asli di balik reverse proxy (Traefik): uvicorn hanya mempercayai
# X-Forwarded-For/Proto dari alamat di FORWARDED_ALLOW_IPS (dibaca uvicorn dari env;
# CIDR didukung sejak uvicorn 0.32). JANGAN isi "*" — klien yang mengakses port BFF
# langsung bisa memalsukan IP (rate limit login, audit).
ENV FORWARDED_ALLOW_IPS=172.16.0.0/12,10.0.0.0/8,127.0.0.1
EXPOSE 7000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "7000", "--proxy-headers"]
