FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/viewer
COPY CrohnTwin_V3/hosted/requirements.txt ./
RUN python -m pip install --no-cache-dir --disable-pip-version-check -r requirements.txt
COPY CrohnTwin_V3/hosted/model.py CrohnTwin_V3/hosted/service.py ./
USER 10001:10001
CMD ["sh", "-c", "exec python -m uvicorn service:app --host 0.0.0.0 --port \"${PORT:-8080}\" --workers 1 --no-access-log --lifespan off --ws none --no-proxy-headers"]
