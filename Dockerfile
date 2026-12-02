FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=5000

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn

COPY . .
RUN chmod +x /app/start_24_7.sh || true

EXPOSE 5000

CMD ["bash", "-c", "python3 /app/staff_availability_bot.py & exec gunicorn --bind 0.0.0.0:${PORT:-5000} --workers 1 --threads 4 app:app"]
