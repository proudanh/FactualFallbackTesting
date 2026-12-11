"""Apply curated evidence and probes to the original CounterFact snapshot."""
import argparse
import hashlib
import json
from pathlib import Path

from scripts.counterfact import SNAPSHOT, normalize
from scripts.task_a import write_rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("curation", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    raw = args.source.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SNAPSHOT:
        raise ValueError("CounterFact SHA-256 mismatch")
    curated = json.loads(args.curation.read_text())
    candidates = []
    pending = []
    for item in json.loads(raw):
        row = normalize(item)
        case_id = str(item["case_id"])
        if case_id not in curated:
            pending.append({"fact_id": row["fact_id"], "reason": "pending_fact_evidence_review"})
            continue
        identity = curated[case_id]
        candidates.append({
            **row, "split": "dev", **identity, "candidate_status": "eligible",
            "source": {**row["source"], "dataset": "CounterFact"},
            "evidence": {
                "subject": f'https://www.wikidata.org/wiki/{identity["subject_id"]}',
                "old": {"field": row["evidence_fields"]["old"], "id": row["target_ids"]["old"],
                        "wikidata": identity.get("wikidata_evidence")},
                "new": {
                    "field": row["evidence_fields"]["new"], "id": row["target_ids"]["new"],
                    "status": "hypothetical_value_from_source",
                },
            },
        })
    if len(candidates) != len(curated):
        raise ValueError("Curated record missing from snapshot")
    write_rows(args.output / "counterfact_candidates.jsonl", candidates)
    write_rows(args.output / "counterfact_pending.jsonl", pending)
    print(f"{len(candidates)} curated candidates; {len(pending)} awaiting review")


if __name__ == "__main__":
    main()
