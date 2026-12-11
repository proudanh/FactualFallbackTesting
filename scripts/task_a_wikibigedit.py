"""Verify curated same-scope corrections against pinned WikiBigEdit rows."""
import argparse
from functools import lru_cache
import hashlib
import json
from pathlib import Path

from scripts.task_a import write_rows

REVISION = "8ddfff0ada5496ce1f0a4989b7a49dd0546be010"
SOURCE = f"https://huggingface.co/datasets/lukasthede/WikiBigEdit/resolve/{REVISION}"
SNAPSHOT_HASHES = {
    "wiki_big_edit_20240220_20240301.json": "066ea156f92b3331651b3bf99ce0d42d54c315a9b4738a093f0dde9d9bd3a3cd",
    "wiki_big_edit_20240301_20240320.json": "bd37dee1615423f227aadc0e66c6ff271f132141cc1e2c68499ffdd03e29a812",
    "wiki_big_edit_20240320_20240401.json": "55332232d064fd19de9004e87180c71b7757c6ecff989e096b6ba2dd178053be",
    "wiki_big_edit_20240401_20240501.json": "e62bb7ce764e4eebcd17b9a72db1c2526a7e987fb0aa5ed0100cac0eb0afa5c5",
}
TEMPORAL_ROLES = {"P6", "P35", "P39", "P69", "P102", "P108", "P286", "P488", "P551"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshots", type=Path)
    parser.add_argument("pairs", type=Path)
    parser.add_argument("curation", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    curated = json.loads(args.curation.read_text())

    @lru_cache(maxsize=4)
    def snapshot(filename):
        path = args.snapshots / filename
        raw = path.read_bytes()
        sha = hashlib.sha256(raw).hexdigest()
        if sha != SNAPSHOT_HASHES[filename]:
            raise ValueError(f"WikiBigEdit SHA-256 mismatch: {filename}")
        return json.loads(raw), sha

    candidates, excluded = [], []
    for pair in json.loads(args.pairs.read_text()):
        subject = pair["subject_id"]
        relation = pair["relation_id"]
        key = f'{subject}:{relation}:{pair["new_row"]}'
        fact_id = f"wikibigedit:{key}"
        if key not in curated:
            excluded.append({
                "fact_id": fact_id, "pair": pair,
                "reason": "same_scope_evidence_required",
                "temporal_role": relation in TEMPORAL_ROLES,
            })
            continue
        evidence = {}
        records = {}
        for side in ("old", "new"):
            filename = pair[f"{side}_source"].replace("wikibigedit_", "wiki_big_edit_", 1)
            rows, sha = snapshot(filename)
            row_index = pair[f"{side}_row"]
            record = rows[row_index]
            if (record["subject_id"], record["relation_id"], record["object"]) != (subject, relation, pair[side]):
                raise ValueError(f"Cross-snapshot row mismatch: {fact_id} {side}")
            records[side] = record
            evidence[side] = {
                "url": f"{SOURCE}/{filename}", "file": filename, "row_index": row_index,
                "sha256": sha, "object_id": record["object_id"], "object": record["object"],
                "status": "incorrect_historical_claim" if side == "old" else "corrected_claim",
            }
        review = curated[key]
        evidence["new"].update(url_independent=review["correction_evidence"], detail=review["correction_detail"])
        candidates.append({
            "fact_id": fact_id, "source": {"dataset": "WikiBigEdit", "revision": REVISION},
            "subject_id": subject, "subject": pair["subject"],
            "relation_id": relation, "relation": pair["relation"], "time_scope": None,
            "world_type": "same_scope_correction", "candidate_status": "eligible",
            "split": review.get("split", "dev"),
            "probe_question": review["probe_question"], "o_old": pair["old"], "o_new": pair["new"],
            "edit_prompt": records["new"]["update"], "edit_target": pair["new"],
            "paraphrase_prompts": [records["new"]["rephrase"]],
            "upstream_locality_multihop": {
                key: records["new"].get(key) for key in ("loc", "loc_ans", "mhop", "mhop_ans")
            },
            "evidence": evidence,
        })
    if len(candidates) != len(curated):
        raise ValueError("Curated pair missing")
    write_rows(args.output / "wikibigedit_candidates.jsonl", candidates)
    write_rows(args.output / "wikibigedit_pending.jsonl", excluded)
    print(f"{len(candidates)} same-scope correction candidates; {len(excluded)} pairs awaiting review")


if __name__ == "__main__":
    main()
