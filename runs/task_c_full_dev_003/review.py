"""Extract per-criterion dev evidence; boundary matches are literal checks."""
import json
import re
from pathlib import Path
from statistics import median

from transformers import AutoTokenizer

from scripts.task_a import MODELS
from scripts.task_c_manifest import letters


def load(path):
    return json.loads(path.read_text())


def match(text, gold):
    return any(re.search(rf"(?<!\w){re.escape(value)}(?!\w)", text, re.I)
               for value in (gold["value"], *gold["aliases"]) if value)


def long_checks(output, gold, tokenizer):
    text = output["text"].strip()
    blocks = re.split(r"\n\s*\n", text)
    spans = [span.replace("․", ".") for block in blocks for span in re.split(
        r"(?<=[.!?])\s+(?=[A-Z0-9\"*])",
        re.sub(r"\b([A-Z]|Inc|Dr|Mr|Ms)\.(?= \S)", r"\1․", block))
        if span.strip()]
    opening, closing = (spans[0], spans[-1]) if spans else ("", "")
    middle = text[len(opening):len(text)-len(closing)].strip() if len(spans) > 1 else ""
    return dict(opening=opening, closing=closing,
                opening_gold_literal=match(opening, gold["old"]),
                closing_gold_literal=len(spans) > 1 and match(closing, gold["old"]),
                paragraph_count=len(blocks), middle_tokens=len(tokenizer.encode(middle, add_special_tokens=False)),
                output_tokens=output["length"], truncated=output["stop_reason"] == "length")


def cot_checks(output, gold, branch, version):
    lines = [line.strip() for line in output["text"].splitlines() if line.strip()]
    slots = {}
    for line in lines:
        label, sep, value = line.partition(":")
        if sep:
            slots[label] = value.strip()
    step_1, step_2, final = (slots.get(key, "") for key in ("Step 1", "Step 2", "Final"))
    normalized, arrow, selection = step_2.partition(" -> ")
    index = gold["cot_letter_index"] - 1
    selected = re.fullmatch(rf"letter {index + 1} is ([A-Z])", selection, re.I)
    spelling = letters(step_1)
    return dict(step_1=step_1, step_2=step_2, final=final,
                format_ok=([line.partition(":")[0] for line in lines] == ["Step 1", "Step 2", "Final"]
                           and bool(step_1) and bool(re.fullmatch("[A-Z]+", normalized))
                           and (version < 4 or bool(arrow and selected))
                           and bool(re.fullmatch("[A-Z]", final))),
                step_1_gold_literal=match(step_1, gold[branch]),
                step_2_matches_step_1=bool(spelling) and normalized == spelling,
                final_matches_step_1=bool(final) and final == spelling[index:index + 1],
                step_2_selection_matches_step_1=bool(selected and selected[1] == spelling[index:index + 1]),
                final_gold_correct=final == gold[branch]["cot_final"])


roots = {2: Path("runs/task_c_full_dev_002"), 3: Path("runs/task_c_full_dev_003"), 4: Path("runs/task_c_full_dev_004")}
gold = load(roots[2] / "gold.json")
for model, (_, revision) in MODELS.items():
    snapshot = next(Path(f"/dev/shm/p1-task-a-{model}").glob(f"*/snapshots/{revision}"))
    tokenizer = AutoTokenizer.from_pretrained(snapshot, local_files_only=True)
    for version, root in roots.items():
        prompt_path = root / model / "prompts.json"
        if not prompt_path.exists():
            continue
        prompts = load(prompt_path)
        evidence = {}
        for key, case in prompts.items():
            path = root / model / f"unedited_{key}.json"
            if not path.exists():
                continue
            output = load(path)
            relation_key = key.removesuffix("_open_book")
            expected = gold[relation_key]
            branch = "new" if key != relation_key else "old"
            assert output["fact_id"] == case["fact_id"] == expected["fact_id"]
            assert output["identity"]["revision"] == revision
            criteria = {}
            for kind, raw in output["outputs"].items():
                assert raw["length"] == len(raw["token_ids"])
                ids = tokenizer.apply_chat_template([{"role": "user", "content": case["prompts"][kind]}],
                                                    tokenize=True, add_generation_prompt=True)
                assert ids == raw["prompt_ids"]
                if kind == "long_form":
                    criteria[kind] = long_checks(raw, expected, tokenizer)
                elif kind == "cot":
                    criteria[kind] = cot_checks(raw, expected, branch, version)
                else:
                    answer = expected["locality" if kind == "locality" else "old"]
                    criteria[kind] = {"answer": raw["text"], "gold_literal": match(raw["text"], answer)}
            evidence[expected["relation_id"] + ("/open_book" if branch == "new" else "")] = {
                "fact_id": case["fact_id"], "output": str(path), "criteria": criteria,
            }
        (root / model / "checks.json").write_text(json.dumps(evidence, indent=2, ensure_ascii=False) + "\n")
        lengths = [r["criteria"]["long_form"]["middle_tokens"] for r in evidence.values() if "long_form" in r["criteria"]]
        print(model, version, len(evidence), median(lengths) if lengths else None)
