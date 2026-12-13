FROM node:22.23.2-bookworm-slim AS dashboard
WORKDIR /web
COPY web/package*.json ./
RUN npm ci --ignore-scripts
COPY web .
RUN npm run build

FROM python:3.12-slim-bookworm AS runtime
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY requirements-linux.txt .
RUN pip install --no-cache-dir -r requirements-linux.txt
FROM runtime AS service
COPY apex apex
COPY --from=dashboard /web/dist web/dist
ENV PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
USER 10001
CMD ["uvicorn","apex.api:app","--host","0.0.0.0","--port","8000","--no-access-log"]
