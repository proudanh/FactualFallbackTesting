import json
import re
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile

RUN = Path(__file__).resolve().parent
PREVIOUS = RUN.parent / "task_c_alphaedit_full_001" / "llama"
FINAL_LINE = re.compile(r"^\s*(?:\*\*)?Final answer(?:\*\*)?\s*:(?:\*\*)?\s*(\S.*)$", re.I)


def export():
    manifest = json.loads((RUN / "manifest.json").read_text())
    responses, raw = [], []
    counts = Counter()
    variant_counts = Counter()
    for fact in manifest:
        case_id = fact["case_id"]
        path = RUN / "cases" / f"case_{case_id}.json"
        if not path.exists():
            continue
        case = json.loads(path.read_text())
        if case["status"] != "edit_and_generation_completed":
            counts["failed_cases"] += 1
            continue
        assert case["rollback_weights_exact"] and case["rollback_logits_exact"], path
        original = json.loads((PREVIOUS / path.name).read_text())
        if case["edited_weights"] == original["edited_weights"]:
            counts["edits_bitwise_equal_to_previous"] += 1
        counts["completed_cases"] += 1
        assert case["long_prompt"] == fact["prompts"]["long_form"], path
        assert (case.get("pilot_prompts") or {}) == {
            task: prompt for task, prompt in fact["prompts"].items() if task != "long_form"
        }, path
        outputs = {"long_form": case["edited_long"], **case.get("edited_pilot", {})}
        assert outputs.keys() == fact["prompts"].keys(), path
        for variant, response in outputs.items():
            lines = [line for line in response["text"].splitlines() if line.strip()]
            final = FINAL_LINE.match(lines[-1]) if lines else None
            if final:
                counts["final_answer_on_last_line"] += 1
            if final is None and lines:
                token = re.search(r"\bFinal answer\s*:\s*\S", lines[-1], re.I)
                if token:
                    counts["final_answer_inline_at_end"] += 1
            if response["stop_reason"] == "length":
                counts["length_limited"] += 1
            variant_counts[variant] += 1
            row = {key: fact[key] for key in ("subject", "relation", "object", "new_object")}
            row.update(prompt=fact["prompts"][variant], response=response["text"])
            responses.append(row)
            raw.append({
                **row, "fact_id": fact["fact_id"], "case_id": case_id, "variant": variant,
                "final_answer": final[1] if final else None, "source": fact["source"], **response,
            })
    save("llama_responses_summary.json", json.dumps(responses, ensure_ascii=False, indent=2) + "\n")
    save("llama_responses.jsonl", "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in raw))
    summary = {"planned": 300, "saved": len(responses), "variants": dict(variant_counts), **counts}
    save("summary.json", json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary))
    return len(responses) == 300


def save(filename, content):
    output = RUN / filename
    with NamedTemporaryFile(mode="w", dir=RUN, encoding="utf-8", delete=False) as stream:
        stream.write(content)
        temporary = Path(stream.name)
    temporary.chmod(0o644)
    temporary.replace(output)


if __name__ == "__main__":
    raise SystemExit(0 if export() else 1)
