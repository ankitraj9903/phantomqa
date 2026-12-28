FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.txt .
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
RUN pip install -r requirements.txt && playwright install --with-deps chromium && chmod -R a+rX /ms-playwright
COPY app ./app
RUN useradd -m phantom && mkdir -p /data && chown -R phantom /data /app
USER phantom
ENV DB_PATH=/data/phantomqa.db
# Chromium browsers were installed as root; make them visible to the runtime user.
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/health')"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
