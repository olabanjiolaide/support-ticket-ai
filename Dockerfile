FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    SUPPORT_TICKET_MODEL_DIR=/model SUPPORT_TICKET_REQUESTS_DB=/tmp/requests.sqlite3 \
    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
WORKDIR /app
COPY requirements.txt LICENSE ./
RUN python -m pip install --no-cache-dir -r requirements.txt && python -m pip check
COPY support_ticket_ai/ support_ticket_ai/
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=4s --start-period=30s --retries=3 \
    CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/readyz', timeout=3).close()"]
CMD ["python", "-m", "uvicorn", "support_ticket_ai.api:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--no-proxy-headers"]
