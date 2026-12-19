FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir fastapi uvicorn python-multipart openpyxl defusedxml
COPY backend backend
COPY ui ui
COPY run.py .
USER 10001
CMD ["sh","-c","exec python -m uvicorn run:app --host 0.0.0.0 --port ${PORT:-8080} --limit-concurrency 20 --no-access-log"]
