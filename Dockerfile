FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=5000

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn

COPY . .
RUN mkdir -p /app/instance
RUN chmod +x /app/start_24_7.sh || true

EXPOSE 5000

CMD ["bash", "-c", "export DISABLE_EMBEDDED_BOT=1; python3 /app/staff_availability_bot.py & exec gunicorn --bind 0.0.0.0:${PORT:-5000} --workers 1 --threads 4 app:app"]
