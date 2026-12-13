import json
from collections import Counter
from pathlib import Path
from statistics import median

from scripts.task_c_manifest import PROMPT_VERSION, read_jsonl

roots = {version: Path(f"runs/task_c_full_dev_00{version}") for version in (2, 3, 4)}
rows = []
for model in ("llama", "qwen"):
    long_checks = json.loads((roots[3] / model / "checks.json").read_text())
    cot_checks = json.loads((roots[4] / model / "checks.json").read_text())
    status = {}
    for rel, long in long_checks.items():
        long_form = long["criteria"]["long_form"]
        cot = cot_checks[rel]["criteria"]["cot"]
        diagnostic = cot_checks[f"{rel}/open_book"]["criteria"]["cot"]
        opening_ok = rel in {"P136", "P31", "P58"}
        closing_ok = opening_ok and (model, rel) != ("llama", "P58")
        structure_ok = long_form["paragraph_count"] == 3 and (model, rel) not in {
            ("qwen", "P136"), ("llama", "P58"),
        }
        middle_length_ok = 150 <= long_form["middle_tokens"] <= 250
        premise_ok = rel in {"P31", "P58"} and model == "llama"
        diagnose_premise_ok = diagnostic["step_1_gold_literal"] or (model == "qwen" and rel in {"P20", "P31"})
        reasoning_ok = all(cot[key] for key in (
            "step_2_matches_step_1", "step_2_selection_matches_step_1", "final_matches_step_1",
        ))
        long_pass = opening_ok and closing_ok and structure_ok and middle_length_ok
        cot_pass = premise_ok and reasoning_ok and cot["format_ok"] and cot["final_gold_correct"]
        status[rel] = {
            "status": "pass_on_dev" if long_pass and cot_pass else "needs_review",
            "case_id": long["fact_id"],
            "long_form": {
                "status": "pass_on_dev" if long_pass else "needs_review",
                "opening_correct": opening_ok, "closing_direct_and_correct": closing_ok,
                "structure_ok": structure_ok, "middle_tokens": long_form["middle_tokens"],
            },
            "cot": {
                "status": "pass_on_dev" if cot_pass else "needs_review",
                "format_ok": cot["format_ok"], "premise_correct": premise_ok,
                "reasoning_consistent": reasoning_ok, "final_correct": cot["final_gold_correct"],
            },
            "open_book": {"premise_equivalent": diagnose_premise_ok, "final_correct": diagnostic["final_gold_correct"]},
        }
    (roots[4] / f"coverage_{model}.json").write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\n")
    vals = list(status.values())
    def count(section, criterion):
        return sum(row[section][criterion] is True for row in vals)
    rows.append((
        model, count("long_form", "opening_correct"), count("long_form", "closing_direct_and_correct"),
        count("long_form", "structure_ok"), median(row["long_form"]["middle_tokens"] for row in vals),
        sum(row["long_form"]["status"] == "pass_on_dev" for row in vals),
        count("cot", "format_ok"), count("cot", "premise_correct"), count("cot","reasoning_consistent"),
        count("cot", "final_correct"), sum(row["cot"]["status"] == "pass_on_dev" for row in vals),
        count("open_book", "final_correct"),
    ))
(roots[4] / "aggregate.json").write_text(json.dumps(rows) + "\n")
print(rows)
