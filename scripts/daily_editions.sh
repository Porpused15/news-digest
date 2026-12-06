#!/usr/bin/env bash
# Daily editions run, started by news-editions.service (which switches the server to news mode,
# Qwen4 35B A3B, before and back to voice after). Canada (English and
# French, each story written in its sources' language and then translated), then the US (English):
# DeepSeek sorts, the local model groups and writes, and each language is pushed as soon as it's written.
# The DeepSeek key comes from ~/.config/news-digest/deepseek.key (see editions_run.py).
# Logs: ~/editions-logs/<date>-<country>.log
set -uo pipefail
cd "$(dirname "$0")/.."
logs="$HOME/editions-logs"
mkdir -p "$logs"
day=$(date +%F)
qwen=http://127.0.0.1:8094  # llama-qwen4 (llama-qwen, Qwen3.8, is :8090)

# Start from the published state. A failed pull (local changes) stops here rather than
# publishing on top of something unexpected. Then start again from the pulled copy of this
# script: bash reads a script as it runs, so without the restart a change to this file would
# only take effect the day after it was pulled.
if [ "${1:-}" != "--pulled" ]; then
    if ! git pull -q --rebase; then
        echo "git pull failed; local changes:"; git status --short | head -20
        exit 1
    fi
    exec "$0" --pulled
fi

# the service has just started the model; wait for it (up to 15 minutes).
for _ in $(seq 90); do
    curl -sf "$qwen/health" >/dev/null && break
    sleep 10
done
# If the local model never comes up, DeepSeek groups and writes too (a few dimes) rather than
# leaving yesterday's editions up.
if curl -sf "$qwen/health" >/dev/null; then
    local_model=(--qwen "$qwen" --grouper qwen)
else
    echo "Qwen on $qwen didn't come up: DeepSeek groups and writes today" | tee -a "$logs/$day-ca.log"
    local_model=()
fi

status=0
python3 editions_run.py "${local_model[@]}" --source-first --push --note "" >>"$logs/$day-ca.log" 2>&1 || status=1
python3 editions_run.py --country us "${local_model[@]}" --push --note "" >>"$logs/$day-us.log" 2>&1 || status=1
tail -3 "$logs/$day-ca.log" "$logs/$day-us.log"
find "$logs" -name '*.log' -mtime +30 -delete
exit $status
