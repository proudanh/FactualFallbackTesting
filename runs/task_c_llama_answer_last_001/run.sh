#!/usr/bin/env bash
set -euo pipefail
run=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
repo=$(cd -- "$run/../.." && pwd)
checkpoint=/dev/shm/p1-task-a-llama/models--meta-llama--Meta-Llama-3-8B-Instruct/snapshots/8afb486c1db24fe5011ec46dfbe5b5dccdb575c2
python=/tmp/p1-task-a-venv/bin/python
export HF_HUB_OFFLINE=1 HF_DATASETS_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 TOKENIZERS_PARALLELISM=false
"$python" -B "$run/prepare.py"
for shard in "$checkpoint"/model-000{01,02,03,04}-of-00004.safetensors "$checkpoint/tokenizer.json"; do
  test -s "$shard" || { echo "Missing checkpoint file: $shard" >&2; exit 1; }
done
cd "$repo/.cache/upstream/AlphaEdit"
status=0
"$python" -u "$repo/scripts/alphaedit_native.py" \
  "$repo/.cache/alphaedit/wikipedia_20200501_en_100k" "$checkpoint" \
  --edited-only --checks "$run/cases" --cases 160 --editor-seed 42 --hparams "$repo/configs/p1/alphaedit_llama_1k.json" \
  --records "$run/records.json" --long-prompts "$run/prompts_primary.json" \
  --pilot-prompts "$run/prompts_extra.json" --projector "$repo/artifacts/projector_llama_1k" \
  >> "$run/run.log" 2>&1 || status=$?
export_status=0
"$python" -B "$run/export.py" || export_status=$?
if (( status )); then exit "$status"; fi
exit "$export_status"
