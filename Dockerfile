FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/index.html frontend/vite.config.js ./
COPY frontend/public ./public
COPY frontend/src ./src
RUN npm run build

FROM python:3.13-slim

WORKDIR /srv
ENV PYTHONUNBUFFERED=1

# Installed before the code is copied, so a code change does not reinstall packages.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY alembic.ini .
COPY migrations migrations
COPY app app
COPY --from=web /web/dist frontend/dist

# If the app is ever broken into, the attacker is not root.
RUN useradd --no-create-home appuser
USER appuser

# Bring the tables up to date, then start. "exec" lets the server receive stop signals.
# Render's proxy passes on the visitor's address; the proxy options make uvicorn use it.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
