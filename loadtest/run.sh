#!/bin/sh
# Usage: loadtest/run.sh [results-dir]
set -eu
cd "$(dirname "$0")/.."
OUT="${1:-loadtest/results}"
mkdir -p "$OUT"

if curl -s -o /dev/null http://127.0.0.1:8001/; then
  echo "port 8001 is already in use" >&2
  exit 1
fi

.venv/bin/python loadtest/serve.py &
SERVER=$!
trap 'kill $SERVER 2>/dev/null || true' EXIT
until curl -sf -o /dev/null http://127.0.0.1:8001/api/events.json; do
  kill -0 $SERVER
  sleep 0.2
done

k6 run --no-usage-report --quiet -e VUS=10 -e DURATION=10s loadtest/feed.js >/dev/null

for run in 1 2 3; do
  for vus in 1 10 50 100; do
    echo "run $run, $vus VUs"
    k6 run --no-usage-report --quiet -e VUS=$vus --summary-export "$OUT/vus$vus-run$run.json" loadtest/feed.js \
      >"$OUT/vus$vus-run$run.txt"
  done
done

.venv/bin/python - "$OUT" <<'EOF'
import json, statistics, sys

print(f"\n{'VUs':>4} {'req/s':>7} {'median ms':>10} {'p95 ms':>7} {'p99 ms':>7} {'requests':>9} {'failed':>7}   (median of 3 runs; requests and failed are totals)")
for vus in (1, 10, 50, 100):
    runs = [json.load(open(f"{sys.argv[1]}/vus{vus}-run{r}.json"))["metrics"] for r in (1, 2, 3)]
    mid = lambda f: statistics.median(f(m) for m in runs)
    ms = lambda key: mid(lambda m: m["http_req_duration"][key])
    print(
        f"{vus:>4} {mid(lambda m: m['http_reqs']['rate']):>7.0f} {ms('med'):>10.1f} {ms('p(95)'):>7.1f} {ms('p(99)'):>7.1f}"
        f" {sum(m['http_reqs']['count'] for m in runs):>9} {sum(m['http_req_failed']['passes'] for m in runs):>7}"
    )
EOF
