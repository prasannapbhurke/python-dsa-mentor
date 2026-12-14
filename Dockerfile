FROM python:3.13-slim

WORKDIR /app

COPY requirements-web.txt .
RUN pip install --no-cache-dir -r requirements-web.txt

COPY dsa_mentor/ ./dsa_mentor/
COPY web/ ./web/

EXPOSE 8000

CMD ["sh", "-c", "uvicorn web.server:app --host 0.0.0.0 --port ${PORT:-8000}"]
