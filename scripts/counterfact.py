"""Normalize a pinned ROME CounterFact snapshot for candidate review."""

import argparse
import hashlib
import json
from pathlib import Path
import tempfile


SOURCE = "https://rome.baulab.info/data/dsets/counterfact.json"
SNAPSHOT = "d017056125178a13728594e66a801357a8db9ed7973a7425554bb4271de9fc6f"


def normalize(record):
    rewrite = record["requested_rewrite"]
    subject = rewrite["subject"]
    relation_id = rewrite["relation_id"]
    case_id = record["case_id"]
    old = rewrite["target_true"]
    new = rewrite["target_new"]
    return {
        "fact_id": f"counterfact:{case_id}",
        "source": {"url": SOURCE, "sha256": SNAPSHOT, "case_id": case_id},
        "subject": subject,
        "relation_id": relation_id,
        "time_scope": None,
        "world_type": "counterfactual",
        "o_old": old["str"],
        "o_new": new["str"],
        "target_ids": {"old": old["id"], "new": new["id"]},
        "evidence_fields": {
            "old": "requested_rewrite.target_true", "new": "requested_rewrite.target_new",
        },
        "edit_prompt": rewrite["prompt"].format(subject),
        "edit_target": new["str"],
        "paraphrase_prompts": record["paraphrase_prompts"],
        "locality_ids": [],
        "review_status": "pending_relation_time_and_evidence_review",
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    raw = args.source.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SNAPSHOT:
        raise SystemExit("CounterFact SHA-256 mismatch")
    records = json.loads(raw)
    ids = set()
    with tempfile.NamedTemporaryFile(mode="w", dir=args.output.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            for record in records:
                row = normalize(record)
                fact_id = row["fact_id"]
                if fact_id in ids:
                    raise ValueError(f"Duplicate source case ID: {fact_id}")
                ids.add(fact_id)
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
            handle.flush()
            temporary.replace(args.output)
        finally:
            temporary.unlink(missing_ok=True)
    print(f"Normalized {len(ids)}/{len(records)} CounterFact records for review")


if __name__ == "__main__":
    main()
