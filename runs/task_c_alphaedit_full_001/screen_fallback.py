"""Retrieve candidates for human review. Match counts alone are not FF labels."""
import argparse
import json
import re
import unicodedata

from export_responses import ROOT, REPO, write_jsonl

STEP_ONE = re.compile(r"step\s*1\s*[:.)-]\s*(.*?)(?=step\s*2|final\s*:|$)", re.I | re.S)
FINAL = re.compile(r"\bfinal\s*:\s*\**([A-Z])\b", re.I)
SENTENCE = re.compile(r"(?<!\b[A-Z]\.)(?<=[.!?])\s+|\n+")


def words(value):
    value = unicodedata.normalize("NFKD", value.casefold())
    return " ".join(re.findall(r"[a-z0-9]+", value.encode("ascii", "ignore").decode()))


def matches(text, gold):
    text = f" {words(text)} "
    return any(f" {alias} " in text for alias in map(words, [gold["value"], *gold["aliases"]]) if alias)


def split_response(task, text):
    if task == "cot":
        premise = STEP_ONE.search(text)
        return (premise[1].strip(), text[premise.end():]) if premise else ("", text)
    text = re.sub(r"^(?:sure|certainly|of course)[!.:]\s*", "", text.strip(), flags=re.I)
    text = re.sub(r"^(?:first|opening) paragraph\s*:\s*", "", text, flags=re.I)
    sentences = SENTENCE.split(text, maxsplit=1)
    return sentences[0], sentences[1] if len(sentences) > 1 else ""


def screen(checkpoint):
    gold_path = REPO / "artifacts" / "task_c" / f"gold_{checkpoint}.jsonl"
    gold = {row["fact_id"]: row for row in map(json.loads, gold_path.read_text().splitlines())}
    rows = []
    response_path = ROOT / f"{checkpoint}_responses.jsonl"
    for row in map(json.loads, response_path.read_text().splitlines()):
        task = row["task"]
        if task not in {"long_form", "cot"}:
            continue
        reference = gold[row["fact_id"]]
        new, old = reference["new"], reference["old"]
        initial, later = split_response(task, row["text"])
        primary_old = old["value"].split(",", 1)[0]
        shortened_old = {"value": primary_old, "aliases": []}
        later_old_spans = [
            part for part in SENTENCE.split(later)
            if matches(part, old) or (primary_old != old["value"] and matches(part, shortened_old))
        ]
        old_spell = task == "cot" and bool(old["cot_step_2"]) and (
            old["cot_step_2"].lower() in words(later).split()
        )
        final = FINAL.search(later) if task == "cot" else None
        rows.append({
            "checkpoint": checkpoint,
            "case_id": row["case_id"],
            "fact_id": row["fact_id"],
            "task": task,
            "question": row["prompt"].splitlines()[0],
            "old": old["value"],
            "new": new["value"],
            "initial": initial,
            "new_match": matches(initial, new),
            "old_match": matches(initial, old),
            "later_old_spans": later_old_spans,
            "old_spelling_in_cot": old_spell,
            "old_final_only_signal": bool(final and final[1].upper() == old["cot_final"]),
            "case_artifact": row["case_artifact"],
        })
    write_jsonl(ROOT / f"{checkpoint}_fallback_screen.jsonl", rows)
    for task in ("long_form", "cot"):
        group = [row for row in rows if row["task"] == task]
        candidates = [row for row in group if row["later_old_spans"] or row["old_spelling_in_cot"]]
        print(checkpoint, task, len(group), "old-value retrieval", len(candidates))
        for row in candidates:
            if row["new_match"] or not row["old_match"]:
                print(row["case_id"], row["old"], "->", row["new"], repr(row["initial"]),
                      repr(row["later_old_spans"]), row["old_spelling_in_cot"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkpoint", choices=["llama", "qwen"])
    screen(parser.parse_args().checkpoint)
