#!/usr/bin/env bash
# Record the demo: real Postgres, two real service instances, a real browser, screen capture.
#   ./demo/record.sh [seconds] [outfile]
set -uo pipefail
cd "$(dirname "$0")/.."
DURATION="${1:-66}"
OUT="${2:-demo/ekam-demo.mp4}"
export DISPLAY=:99
set -a; . ./.env; set +a    # Groq key for the model instance
export LLM_RPM=0            # set AFTER .env, so the demo is not paced by the eval throttle

pkill -f 'app.server' 2>/dev/null; pkill -f 'demo/serve.py' 2>/dev/null; pkill Xvfb 2>/dev/null; sleep 0.5

python3 - <<'PY'
import sys
sys.path.insert(0, '.')
import pgserver
pgserver.get_server('/tmp/pgdata2', cleanup_mode=None)
from scripts import make_demo_db
make_demo_db.build_postgres('postgresql://postgres:@/demo?host=/tmp/pgdata2')
print("postgres ready")
PY

DSN='postgresql://postgres:@/demo?host=/tmp/pgdata2'
ENCODED=$(python3 -c "import urllib.parse,sys; print(urllib.parse.quote(sys.argv[1], safe=''))" "$DSN")

DEFAULT_DB_URL="$DSN" LLM_PROVIDERS=groq LLM_PROVIDER=groq LOG_LEVEL=quiet PORT=8000 \
  python3 -m app.server > /tmp/bot8000.log 2>&1 &
DEFAULT_DB_URL="$DSN" LLM_PROVIDER=mock LLM_PROVIDERS=mock LOG_LEVEL=quiet PORT=8001 \
  python3 -m app.server > /tmp/bot8001.log 2>&1 &

# real facts for the closing scenes: live schema, a refused write, the eval summary
DSN="$DSN" python3 - > demo/facts.json <<'PY'
import json, os, sys
sys.path.insert(0, '.')
from app import schema_introspect, sqlsafe
dsn = os.environ["DSN"]
schema = schema_introspect.introspect(dsn)
tables = []
for table in schema.tables:
    fks = ["%s -> %s" % (c.name, c.references) for c in table.columns if c.references]
    tables.append({"name": table.name, "columns": len(table.columns), "rows": table.row_count, "fks": fks})
try:
    sqlsafe.run(dsn, "DELETE FROM orders")
    refused = None
except sqlsafe.UnsafeSQL as exc:
    refused = str(exc)
facts = {"dialect": schema.dialect, "tables": tables, "refused_write": refused}
try:
    facts["eval"] = json.load(open("/tmp/eval-groq2.json"))
except Exception:
    facts["eval"] = {}
json.dump(facts, sys.stdout)
PY

python3 demo/serve.py > /tmp/page.log 2>&1 &

sleep 2
curl -s localhost:8000/health | head -c 200; echo
curl -s localhost:8001/health | head -c 200; echo

Xvfb :99 -screen 0 1440x900x24 > /tmp/xvfb.log 2>&1 &
sleep 1.5
rm -rf /tmp/chrome-demo-profile
google-chrome --no-sandbox --disable-dev-shm-usage --disable-gpu --kiosk \
  --no-first-run --no-default-browser-check --disable-search-engine-choice-screen \
  --disable-features=Translate,MediaRouter --user-data-dir=/tmp/chrome-demo-profile \
  --window-size=1440,900 --app="http://127.0.0.1:8100/demo.html?db=${ENCODED}" \
  > /tmp/chrome.log 2>&1 &
sleep 4

# Capture frames with scrot and encode them: this ffmpeg build has no x11grab.
rm -rf /tmp/frames; mkdir -p /tmp/frames
START=$(date +%s)
i=0
while [ $(( $(date +%s) - START )) -lt "$DURATION" ]; do
  scrot -o "/tmp/frames/f$(printf %05d "$i").png" 2>/dev/null
  i=$((i+1))
  sleep 0.10
done
ELAPSED=$(( $(date +%s) - START ))
FPS=$(python3 -c "print(max(1, round($i / max(1,$ELAPSED))))")
echo "captured $i frames over ${ELAPSED}s -> ${FPS} fps"
ffmpeg -y -framerate "$FPS" -i /tmp/frames/f%05d.png \
  -c:v libx264 -preset veryfast -crf 23 -pix_fmt yuv420p "$OUT" > /tmp/ffmpeg.log 2>&1
echo "encode exit=$?"

pkill -f 'app.server'; pkill -f 'demo/serve.py'; pkill Xvfb; pkill -f google-chrome
ls -la "$OUT"
