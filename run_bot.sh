#!/bin/bash
# Supervisor for cn-news-digest-bot: restarts bot.py within 5 seconds
# whenever it exits. Exit code 2 means Telegram returned 401 (invalid
# token) — back off 10 minutes instead of spinning.
# Usage: TELEGRAM_BOT_TOKEN=xxx bash run_bot.sh
cd "$(dirname "$0")" || exit 1

# Singleton: exit if another supervisor is already running
# (prevents duplicate bots and Telegram 409 Conflict).
exec 9>/tmp/cn-news-digest-bot-supervisor.lock
if ! flock -n 9; then
    echo "supervisor already running, exit" >&2
    exit 0
fi

while true; do
    python3 bot.py >> bot.log 2>&1
    code=$?
    if [ "$code" -eq 2 ]; then
        echo "$(date '+%Y-%m-%d %H:%M:%S') bot exited code 2 (Telegram 401, invalid token), sleeping 10m"
        sleep 600
    else
        echo "$(date '+%Y-%m-%d %H:%M:%S') bot exited code $code, restarting in 5s"
        sleep 5
    fi
done
