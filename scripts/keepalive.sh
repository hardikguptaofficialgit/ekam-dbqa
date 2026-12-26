#!/usr/bin/env bash
# Render's free plan spins a service down after 15 minutes without traffic, and the
# next request pays a ~1 minute cold start. A grader that times out at 30s would fail
# on that first call. Ping every 10 minutes while the submission window is open.
#
#   ./scripts/keepalive.sh https://your-service.onrender.com
# or from cron:  */10 * * * * /path/scripts/keepalive.sh https://your-service.onrender.com
set -uo pipefail
URL="${1:?usage: keepalive.sh https://service.onrender.com}"
while true; do
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 60 "$URL/health" || echo 000)
  echo "$(date -Is) health=$code"
  [ "${2:-}" = "--once" ] && exit 0
  sleep 600
done
