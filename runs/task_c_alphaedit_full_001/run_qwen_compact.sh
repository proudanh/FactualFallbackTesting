#!/usr/bin/env bash
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
repo=$(cd -- "$root/../.." && pwd)
checkpoint=/dev/shm/p1-task-a-qwen/models--Qwen--Qwen2.5-7B-Instruct/snapshots/a09a35458c702b33eeacc393d103063234e8bc28
python=/tmp/p1-task-a-venv/bin/python
export HF_HUB_OFFLINE=1 HF_DATASETS_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 TOKENIZERS_PARALLELISM=false
cd "$repo/.cache/upstream/AlphaEdit"
if [[ ! -s "$root/qwen_projector/manifest.json" ]]; then
  "$python" -u "$root/build_qwen_projector.py" "$checkpoint" >> "$root/qwen/projector.log" 2>&1
fi
set +e
"$python" -u "$repo/scripts/alphaedit_native.py" \
  "$repo/.cache/alphaedit/wikipedia_20200501_en_100k" "$checkpoint" \
  --checks "$root/qwen" --cases 160 --editor-seed 42 --hparams "$root/qwen_alphaedit_1k.json" \
  --records "$root/qwen_records.json" --long-prompts "$root/qwen_long.json" \
  --pilot-prompts "$root/qwen_other.json" --baseline "$repo/runs/task_c_full_001/qwen" \
  --independent-rank-one --projector "$root/qwen_projector" >> "$root/qwen/run.log" 2>&1
generation_status=$?
"$python" -B "$root/export_responses.py" qwen
export_status=$?
"$python" -B "$root/screen_fallback.py" qwen > "$root/qwen_fallback_screen.log"
screen_status=$?
if (( generation_status )); then exit "$generation_status"; fi
if (( export_status )); then exit "$export_status"; fi
exit "$screen_status"
