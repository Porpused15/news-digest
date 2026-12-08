#!/usr/bin/env bash
# Lab editions, started by news-lab.service after the morning editions (news-editions.service,
# OnSuccess=). Reads the day's runs again with no deadline: candidate prompts (prompts/editions/next/),
# article bodies, and how each story was covered (lab_run.py). Publishes editions-lab/ and
# editions-lab-us/ for the Lab app. Logs: ~/editions-logs/<date>-lab-<country>.log
set -uo pipefail
cd "$(dirname "$0")/.."
logs="$HOME/editions-logs"
mkdir -p "$logs"
day=$(date +%F)
qwen=http://127.0.0.1:8094

if [ "${1:-}" != "--pulled" ]; then
    git pull -q --rebase || { echo "git pull failed"; git status --short | head -20; exit 1; }
    exec "$0" --pulled
fi
for _ in $(seq 90); do
    curl -sf "$qwen/health" >/dev/null && break
    sleep 10
done
curl -sf "$qwen/health" >/dev/null || { echo "Qwen on $qwen didn't come up: no lab today"; exit 1; }

# Canada and the US side by side: the model's slots take calls from both (the US has no rewrite, so
# it reads coverage while Canada is still being rewritten).
python3 lab_run.py --country ca --qwen "$qwen" --push >>"$logs/$day-lab-ca.log" 2>&1 & ca=$!
python3 lab_run.py --country us --qwen "$qwen" --push >>"$logs/$day-lab-us.log" 2>&1 & us=$!
status=0
wait $ca || status=1
wait $us || status=1
tail -3 "$logs/$day-lab-ca.log" "$logs/$day-lab-us.log"
exit $status
