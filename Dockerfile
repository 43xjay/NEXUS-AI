FROM node:24-bookworm-slim AS frontend
WORKDIR /build
COPY package*.json ./
RUN npm ci
COPY index.html tsconfig.json vite.config.ts ./
COPY ui ./ui
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home nexus && mkdir /data && chown nexus /data
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DATABASE_URL=sqlite:////data/nexus.db
COPY --chown=nexus:nexus server ./server
COPY --chown=nexus:nexus migrations ./migrations
COPY --from=frontend --chown=nexus:nexus /build/dist ./dist
USER nexus
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import os, urllib.request, json; assert json.load(urllib.request.urlopen('http://127.0.0.1:' + os.environ.get('PORT','3000') + '/health',timeout=4))['ok']"
CMD ["sh","-c","exec python -m uvicorn server.main:app --host 0.0.0.0 --port \"${PORT:-3000}\" --workers 1 --no-access-log"]
