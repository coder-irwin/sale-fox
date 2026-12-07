# Sale-Fox API + dashboard + HTTP scrapers.
# Checkout automation, order tracking and browser-profile scrapers need the operator's signed-in Chrome
# profiles and run on the host (see docs/DEPLOYMENT_GUIDE.md); they are not available inside this image.

# ---- stage 1: build the React dashboard ----
FROM node:22-alpine AS frontend
WORKDIR /src
COPY sale-fox-frontend-main/package.json sale-fox-frontend-main/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY sale-fox-frontend-main/ ./
RUN npm run build

# ---- stage 2: Python runtime ----
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 PORT=5077 SALEFOX_SERVER=waitress \
    FRONTEND_DIR=/app/frontend SALEFOX_DB=/data/salefox.sqlite3 \
    PRICE_WATCH_DIR=/data/price_watch AUTOMATION_ORDERS_LOG=/data/orders/orders.csv \
    ORDER_TRACKING_INTERVAL_HOURS=0 HOME=/home/salefox
RUN useradd --create-home --uid 10001 salefox && mkdir -p /data /app /home/salefox/.sale-fox \
 && chown salefox:salefox /data /home/salefox/.sale-fox && chmod 700 /home/salefox/.sale-fox
WORKDIR /app/backend
COPY sale-fox-backend-main/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=salefox:salefox sale-fox-backend-main/ ./
COPY --from=frontend --chown=salefox:salefox /src/dist /app/frontend/dist
# every runtime write (scrape results, GST checks, tracking, health) goes under backend/data -> the /data volume
RUN ln -s /data /app/backend/data
USER salefox
EXPOSE 5077
VOLUME ["/data", "/home/salefox/.sale-fox"]
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:5077/health', timeout=4).status == 200 else 1)"
CMD ["python", "app.py"]
