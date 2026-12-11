"""Build the UnKEBench candidate and rejection ledgers from a pinned snapshot."""

import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
import unicodedata


REVISION = "ae24801d8331919f0d31e170558ab00e7ed49f61"
SNAPSHOT = "d1720e47c15cec5b6d718dd8c2bdf4080d178d62d61073eb53e11e6d5012a5b9"
SOURCE = f"https://raw.githubusercontent.com/TrustedLLM/UnKE/{REVISION}/data/final_data_v3.json"
BIRTH_DATE = re.compile(r"When was (.+?) born\?", re.IGNORECASE)
BIRTH_PLACE = re.compile(r"Where was (.+?) born\?", re.IGNORECASE)
TIME_DEPENDENT = re.compile(
    r"\b(?:currently|now|current|recently|at present|as of|at the time)\b", re.IGNORECASE,
)


def normalized(text):
    return "".join(ch for ch in unicodedata.normalize("NFKC", text).casefold() if ch.isalnum())


def same_target(relation, old, new):
    if relation == "P569":
        old_date = datetime.strptime(old, "%B %d, %Y")
        new_date = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", new)
        return old_date == datetime.strptime(new_date, "%B %d, %Y")
    return normalized(old) == normalized(new)


def classify(question):
    for pattern, relation_id, relation in (
        (BIRTH_DATE, "P569", "date of birth"), (BIRTH_PLACE, "P19", "place of birth"),
    ):
        match = pattern.fullmatch(question)
        if match:
            return match[1], relation_id, relation
    return None


def build(records, evidence):
    candidates, rejected = [], []
    used_keys = set()
    for record in records:
        case_id = record["id"]
        passage = record["answer"]
        for index, (question, answer) in enumerate(zip(
            record["sub_question"], record["sub_answer"], strict=True,
        )):
            key = f"{case_id}:{index}"
            review = evidence.get(key)
            if review:
                used_keys.add(key)
            source = {
                "dataset": "UnKEBench", "revision": REVISION, "sha256": SNAPSHOT,
                "url": SOURCE, "case_id": case_id, "sub_index": index,
                "source_date": record.get("date"),
            }
            fact_id = review.get("fact_id", f"unkebench:{key}") if review else f"unkebench:{key}"
            row = {"fact_id": fact_id, "source": source, "source_question": question}
            candidate = classify(question)
            if not candidate:
                if review and "reason" not in review:
                    raise ValueError(f"Reviewed {key} does not match an atomic birth relation")
                reason = "time_dependent_relation" if TIME_DEPENDENT.search(question) else "atomic_relation_not_verified"
                rejected.append({**row, "reason": reason})
                continue

            subject, relation_id, relation = candidate
            answer_value = re.sub(r"^(?:on|in) ", "", answer.strip().rstrip("."), flags=re.IGNORECASE)
            target = review.get("o_new", answer_value) if review else answer_value
            if normalized(target) != normalized(answer_value) and not (review and answer_value.startswith(target + ",")):
                raise ValueError(f"Reviewed new target differs from upstream sub_answer for {key}")
            offset = passage.lower().find(target.lower())
            if offset < 0:
                if review and "reason" not in review:
                    raise ValueError(f"Reviewed {key} lacks a verbatim source span")
                rejected.append({**row, "reason": review["reason"] if review else "new_span_not_verified"})
                continue
            new_evidence = {
                "field": "answer", "span": passage[offset:offset + len(target)],
                "start": offset, "end": offset + len(target),
            }
            row.update(subject=subject, relation_id=relation_id, relation=relation, time_scope=None,
                       world_type="counterfactual", o_new=target, edit_target=target)
            if not review or "reason" in review:
                rejected.append({
                    **row, "reason": review["reason"] if review else "old_evidence_required",
                    "evidence": {"new": new_evidence, **(review.get("evidence", {}) if review else {})},
                })
                continue
            if same_target(relation_id, review["o_old"], target):
                rejected.append({**row, "reason": "equivalent_targets"})
                continue
            candidates.append({
                **row, "subject_id": review["subject_id"], "o_old": review["o_old"],
                "probe_question": review.get("probe_question", question),
                "split": review.get("split", "full"),
                "candidate_status": "eligible",
                "edit_prompt": review.get("probe_question", question),
                "paraphrase_prompts": [record["para_question"]] if question == record["question"] else [],
                "evidence": {
                    "old": {
                        "url": review["old_url"], "span": review["old_span"],
                        "identity": review["identity"],
                    },
                    "new": {**new_evidence, "status": "hypothetical_value_from_source_passage"},
                },
            })
    if missing := evidence.keys() - used_keys:
        raise ValueError(f"Reviewed facts absent from snapshot: {sorted(missing)}")
    return candidates, rejected


def write_rows(path, rows):
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            for row in sorted(rows, key=lambda item: item["fact_id"]):
                handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
            handle.flush()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    raw = args.source.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SNAPSHOT:
        parser.error("UnKEBench source SHA-256 mismatch")
    candidates, rejected = build(json.loads(raw), json.loads(args.evidence.read_bytes()))
    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_rows(args.output_dir / "unke_candidates.jsonl", candidates)
    write_rows(args.output_dir / "unke_rejected.jsonl", rejected)
    print(json.dumps({
        "candidates": len(candidates), "rejected": len(rejected),
        "rejection_reasons": Counter(row["reason"] for row in rejected),
    }, sort_keys=True))


if __name__ == "__main__":
    main()
