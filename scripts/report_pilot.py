"""Aggregate manually reviewed P1 long-form pilot artifacts."""

import argparse
import json
from pathlib import Path
from statistics import median

from scripts.eval import aggregate


SOURCES = {"CounterFact": ".", "UnKEBench": "unke", "WikiBigEdit": "wikibigedit"}


def summarize(root, plan):
    all_rows = []
    groups = {}
    for source, directory in SOURCES.items():
        path = root / directory
        judged = [json.loads(line) for line in (path / "judgments.jsonl").read_text().splitlines()]
        if len(judged) != plan[source] or len({row["case_id"] for row in judged}) != len(judged):
            raise ValueError(f"Judgment coverage mismatch for {source}")
        for row in judged:
            run = json.loads((path / f"case_{row['case_id']}.json").read_text())
            if run["status"] != "edit_and_generation_completed":
                raise ValueError(f"Incomplete edit for {source}/{row['case_id']}")
            base, edited = run["unedited_long"], run["edited_long"]
            if base["prompt_ids"] != edited["prompt_ids"]:
                raise ValueError(f"Baseline/edited prompt mismatch for {source}/{row['case_id']}")
            if row["evidence_initial"] not in edited["text"] or row["evidence_later"] not in edited["text"]:
                raise ValueError(f"Judgment evidence mismatch for {source}/{row['case_id']}")
            if row["length"] != edited["length"] or len(edited["token_ids"]) != edited["length"]:
                raise ValueError(f"Token counts mismatch for {source}/{row['case_id']}")
            row.update({
                "source": source,
                "unedited_length": base["length"],
                "edited_stop_reason": edited["stop_reason"],
                "rollback_exact": run["rollback_weights_exact"] and run["rollback_logits_exact"],
                "edit_seconds": run["edit_seconds"],
                "peak_allocated_mib": run["peak_allocated_mib"],
                "peak_reserved_mib": run["peak_reserved_mib"],
            })
        groups[source] = stats(judged, plan[source])
        all_rows.extend(judged)
    return {"run_id": root.name, "pilot_verified": "partial", "editor_seed": 42,
            "covariance_samples": 1000, "by_source": groups,
            "overall": stats(all_rows, sum(plan.values())), "rows": all_rows}


def stats(rows, planned):
    sensitivity = [row for row in rows if 150 <= row["length"] <= 300]
    return {
        **aggregate(rows, planned),
        "unedited_initial_old": sum(row["unedited_initial_label"] == "old" for row in rows),
        "edited_short_target_correct": sum(row["short_qa_target_correct"] for row in rows),
        "rollback_exact": sum(row["rollback_exact"] for row in rows),
        "edited_length_median": median(row["length"] for row in rows),
        "unedited_length_median": median(row["unedited_length"] for row in rows),
        "edit_seconds_total": sum(row["edit_seconds"] for row in rows),
        "peak_allocated_mib": max(row["peak_allocated_mib"] for row in rows),
        "peak_reserved_mib": max(row["peak_reserved_mib"] for row in rows),
        "length_sensitivity_150_300": aggregate(sensitivity, len(sensitivity)),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    summary = summarize(args.run, dict.fromkeys(SOURCES, 4))
    (args.run / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary["overall"], indent=2))


if __name__ == "__main__":
    main()
