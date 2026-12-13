"""Check literal gold mentions at long-form sentence boundaries."""
from collections import Counter
import json
from pathlib import Path
import re
import unicodedata

from scripts.task_c_manifest import read_jsonl, write_jsonl

root = Path(__file__).resolve().parent
repo = root.parents[1]


def normalized(value):
    plain = "".join(c for c in unicodedata.normalize("NFKD", value.casefold())
                    if not unicodedata.combining(c))
    return " ".join(re.findall(r"[^\W_]+", plain))


def has_value(sentence, values):
    text = f" {normalized(sentence)} "
    return any(v and f" {v} " in text for v in map(normalized, values))


for model in ("llama", "qwen"):
    gold = {r["fact_id"]: r["old"] for r in read_jsonl(repo / f"artifacts/task_c/gold_{model}.jsonl")}
    rows = []
    for file in sorted((root / model).glob("unedited_*.json")):
        data = json.loads(file.read_text())
        out = data["outputs"]["long_form"]
        text = out["text"].strip()
        safe = re.sub(r"\b(Mr|Mrs|Ms|Dr|St|Jr|Sr|Inc|No|[A-Z])\.(?=\s|[A-Z])", r"\1․", text)
        parts = [part.strip().replace("․", ".") for part in
                 re.split(r"\n\s*\n|(?<=[.!?])\s+(?=[A-Z0-9“\"*])", safe) if part.strip()]
        opening = parts[0] if parts else ""
        closing = parts[-1] if len(parts) > 1 and out["stop_reason"] != "length" else ""
        answer = gold[data["fact_id"]]
        values = [answer["value"], *answer["aliases"]]
        rows.append({"fact_id": data["fact_id"], "opening": opening, "closing": closing,
                     "gold": answer, "opening_gold_mention": has_value(opening, values),
                     "closing_gold_mention": has_value(closing, values)})
    write_jsonl(root / model / "long_form_gold_audit.jsonl", rows)
    print(model, len(rows), Counter((r["opening_gold_mention"], r["closing_gold_mention"]) for r in rows))
    for key in ((True,False),(False,True),(True,True),(False,False)):
        for item in [r for r in rows if (r["opening_gold_mention"],r["closing_gold_mention"])==key][:3]:
            print(key,item["fact_id"],item["gold"]["value"],item["opening"],"|",item["closing"])
