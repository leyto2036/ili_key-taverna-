#!/usr/bin/env bash
set -e
cd "$HOME/Taverna"

if [ -f ".env" ]; then
  set -a
  source ".env"
  set +a
fi

if [ -f ".env.bot" ]; then
  set -a
  source ".env.bot"
  set +a
fi

mkdir -p instance

# Запускаем веб-приложение (если ещё не запущено)
if ! pgrep -f "python3.*app.py" >/dev/null 2>&1 && ! pgrep -f "gunicorn.*app:app" >/dev/null 2>&1; then
  nohup python3 app.py > instance/web.log 2>&1 &
  sleep 2
fi

# Запускаем 24/7 бота наличия (перезапускаем, если уже висел старый процесс)
pkill -f "python3.*staff_availability_bot.py" >/dev/null 2>&1 || true
nohup python3 staff_availability_bot.py > instance/bot.log 2>&1 &
sleep 1

echo "Запущено. Логи: ~/Taverna/instance/web.log и ~/Taverna/instance/bot.log"
