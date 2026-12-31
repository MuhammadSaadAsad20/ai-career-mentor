# The whole product in one image: the built web app, and the API that serves it.

FROM node:26-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web ./
RUN npm run build

# The Python version that CI tests with.
FROM python:3.12-slim
WORKDIR /srv
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY alembic.ini ./
COPY migrations ./migrations
COPY scripts ./scripts
COPY app ./app
COPY --from=web /web/dist ./web/dist

# If somebody breaks in through the app, they cannot change its files.
RUN useradd --system --no-create-home app
USER app

# exec lets the server receive the signal to stop, so that it can finish the requests it has. One
# worker, because an instance has 512 MB, and the limit in passwords.py counts per process.
CMD ["sh", "-c", "exec python -m uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-10000} --workers 1 --no-server-header"]
