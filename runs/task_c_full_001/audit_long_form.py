"""Audit structural signals. Human review is required for semantic correctness."""
import json
import re
from collections import Counter
from pathlib import Path
from statistics import median

from transformers import AutoTokenizer
from scripts.task_a import MODELS

root = Path(__file__).resolve().parent
summary = {}
for model, (_, revision) in MODELS.items():
    snapshot = next(Path(f"/dev/shm/p1-task-a-{model}").glob(f"*/snapshots/{revision}"))
    tok = AutoTokenizer.from_pretrained(snapshot, local_files_only=True)
    rows = []
    for file in sorted((root / model).glob("unedited_*.json")):
        raw = json.loads(file.read_text())
        out = raw["outputs"]["long_form"]
        parts = re.split(r"\n\s*\n", out["text"].strip()) if out["text"].strip() else []
        ends = parts[:1] + parts[-1:] if len(parts) >= 2 else []
        def sentence_like(part):
            clean = re.sub(r"\b(?:Mr|Mrs|Ms|Dr|St|Jr|Sr|Inc|[A-Z])\.(?=\s|[A-Z])", "", part)
            return bool(re.fullmatch(r"[^.!?]+[.!?][\"'”’]*", clean.strip()))
        middle = "\n\n".join(parts[1:-1])
        count = len(tok.encode(middle, add_special_tokens=False))
        rows.append(dict(fact_id=raw["fact_id"], output=file.name, paragraphs=len(parts),
                         opening_sentence_like=bool(ends and sentence_like(ends[0])),
                         closing_sentence_like=bool(ends and sentence_like(ends[1])),
                         middle_tokens=count, truncated=out["stop_reason"]=="length"))
    exact = [r for r in rows if r["paragraphs"] == 3]
    shape = [r for r in exact if r["opening_sentence_like"] and r["closing_sentence_like"] and not r["truncated"]]
    summary[model] = dict(audited=len(rows), paragraphs=dict(Counter(r["paragraphs"] for r in rows)),
                          exactly_three=len(exact), structural_proxy_pass=len(shape),
                          proxy_with_middle_150_250=sum(150 <= r["middle_tokens"] <= 250 for r in shape),
                          median_middle_tokens_exactly_three=median(r["middle_tokens"] for r in exact) if exact else None,
                          truncated=sum(r["truncated"] for r in rows))
    (root / model / "long_form_audit.jsonl").write_text("".join(json.dumps(row)+"\n" for row in rows))
(root / "long_form_audit_summary.json").write_text(json.dumps(summary, indent=2)+"\n")
print(json.dumps(summary,indent=2))
