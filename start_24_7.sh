#!/usr/bin/env bash
set -e
cd "$HOME/Taverna"

if [ -f ".env" ]; then
  set -a
  source ".env"
  set +a
fi

mkdir -p instance

# Не запускаем встроенный polling, если уже есть отдельный процесс бота.
if pgrep -f "python3.*staff_availability_bot.py" >/dev/null 2>&1; then
  export DISABLE_EMBEDDED_BOT=1
else
  export DISABLE_EMBEDDED_BOT=0
fi

# Запускаем веб-приложение (если ещё не запущено)
if ! pgrep -f "python3.*app.py" >/dev/null 2>&1 && ! pgrep -f "gunicorn.*app:app" >/dev/null 2>&1; then
  nohup python3 app.py > instance/web.log 2>&1 &
  sleep 2
fi

echo "Запущено. Веб-приложение и встроенный бот пишут в ~/Taverna/instance/web.log"
