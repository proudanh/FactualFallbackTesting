#!/usr/bin/env bash
set -euo pipefail
repo="$PWD"
root="$repo/runs/task_c_alphaedit_full_001"
sample="$repo/.cache/alphaedit/wikipedia_20200501_en_100k"
export HF_HUB_OFFLINE=1 HF_DATASETS_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 TOKENIZERS_PARALLELISM=false
cd "$repo/.cache/upstream/AlphaEdit"
if [[ $# == 0 ]]; then set -- llama qwen; fi
for model in "$@"; do
  checkpoint=$(find "/dev/shm/p1-task-a-$model" -path '*/snapshots/*/config.json' -printf '%h\n' | head -1)
  extra=()
  launcher=()
  hparams="$root/qwen_alphaedit_1k.json"
  if [[ "$model" == llama ]]; then
    hparams="$repo/configs/p1/alphaedit_llama_1k.json"
    extra=(--projector "$repo/artifacts/projector_llama_1k")
  else
    launcher=("$root/qwen_no_disk_stats.py")
    sha256sum "${launcher[@]}" > "$root/qwen_launcher.sha256"
  fi
  mkdir -p "$root/$model"
  /tmp/p1-task-a-venv/bin/python -u "${launcher[@]}" "$repo/scripts/alphaedit_native.py" "$sample" "$checkpoint" \
    --checks "$root/$model" --cases 160 --editor-seed 42 --hparams "$hparams" \
    --records "$root/${model}_records.json" --long-prompts "$root/${model}_long.json" \
    --pilot-prompts "$root/${model}_other.json" --baseline "$repo/runs/task_c_full_001/$model" \
    "${extra[@]}" >> "$root/$model/run.log" 2>&1
done
