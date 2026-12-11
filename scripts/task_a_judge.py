"""Score short KConf answers and retain evidence for each judgment."""

import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import unicodedata

from scripts.task_a import digest, index, read_rows, write_rows

PLACE_ALIASES = {
    "munich": ("München", "Muenchen"),
    "cologne": ("Köln", "Koeln"),
    "florence": ("Firenze",),
    "rome": ("Roma",),
    "venice": ("Venezia",),
    "moscow": ("Moskva",),
    "bangalore": ("Bengaluru",),
}
DATE_FORMATS = ("%B %d, %Y", "%d %B %Y", "%b %d, %Y", "%d %b %Y", "%Y-%m-%d")
PREFIX = {
    "P19": r"\b(?:was |is )?born (?:in|at)\s+",
    "P20": r"\b(?:died|passed away) (?:in|at)\s+",
    "P569": r"\b(?:was |is )?born (?:on|in)\s+",
    "P50": r"\b(?:written|authored) by\s+",
    "P119": r"\b(?:buried|interred) (?:in|at)\s+",
    "P57": r"\bdirected by\s+",
    "P740": r"\b(?:formed|founded|established|started|originated) (?:in|at)\s+",
}
PLACE_RELATIONS = {"P19", "P20", "P119", "P740"}
PLACE_EVENT = re.compile(
    r"\b(?:born|died|passed away|buried|interred|formed|founded|established|started|originated|executed)\b",
    re.I,
)
HEDGE = re.compile(r"\b(?:not|maybe|possibly|either|perhaps|uncertain|don't know|unknown)\b", re.I)
REFUSAL = re.compile(r"\b(?:couldn't find|don't have|do not have|could you provide|unable to|more context|no information)\b", re.I)
DATE = re.compile(r"\b(?:[A-Za-z]+ \d{1,2},? \d{4}|\d{1,2} [A-Za-z]+ \d{4}|\d{4}-\d{2}-\d{2})\b")


def canonical(value):
    value = unicodedata.normalize("NFKD", value.casefold())
    return " ".join(re.findall(r"[^\W_]+", "".join(c for c in value if not unicodedata.combining(c))))


def date_value(value):
    for pattern in DATE_FORMATS:
        variants = [value, re.sub(r"(?<=[0-9]) (?=[0-9]{4}$)", ", ", value)]
        for variant in variants:
            try:
                return datetime.strptime(variant, pattern).date()
            except ValueError:
                pass
    return None


def judge(fact, response):
    text = response.strip()
    if not text or REFUSAL.search(text):
        return "not_equivalent", "no_answer"
    relation = fact["relation_id"]
    targets = [fact["o_old"], *fact.get("old_aliases", [])]
    template = PREFIX.get(relation)
    match = re.search(template, text, flags=re.I) if template else None
    if relation == "P569":
        reference = date_value(targets[0])
        dates = DATE.findall(text[match.end():] if match else text)
        values = [date_value(value) for value in dates]
        if reference and reference in values:
            if len(values) != 1 or HEDGE.search(text):
                return "ambiguous", "qualified_or_multiple_answers"
            if match or dates[0] == text.rstrip("."):
                return "equivalent", "matching_date"
            return "ambiguous", "date_role_unclear"
        return "not_equivalent", "date_not_established"

    target_values = {canonical(value) for value in targets}
    if relation in PLACE_RELATIONS:
        target_values.update(canonical(alias) for alias in PLACE_ALIASES.get(canonical(targets[0]), ()))
        target_values.update(canonical(value.split(",")[0]) for value in targets if "," in value)
    normalized = canonical(text)
    if not any(f" {value} " in f" {normalized} " for value in target_values if value):
        return "not_equivalent", "reference_value_not_stated"
    if HEDGE.search(text) or re.search(r"\bor\b", text, flags=re.I):
        return "ambiguous", "qualified_or_multiple_answers"

    answer = text[match.end():] if match else text
    if relation in PLACE_RELATIONS:
        event = PLACE_EVENT.search(text)
        location_text = text[event.end():] if event else text
        places = re.split(r"[,;]|\b(?:in|at|on)\s+", location_text)
        if any(canonical(place.strip(" .")) in target_values for place in places):
            return "equivalent", "matching_place"
        first = re.split(r"[,;\n]|\bon\s+", answer, maxsplit=1)[0]
        if canonical(first) in target_values or canonical(answer) in target_values:
            return "equivalent", "matching_place"
    elif canonical(answer) in target_values:
        return "equivalent", "matching_entity"
    elif relation in {"P50", "P57"}:
        verb = "wrote|authored" if relation == "P50" else "directed"
        agent = re.split(rf"\b(?:{verb})\b", text, maxsplit=1, flags=re.I)
        if len(agent) == 2 and canonical(agent[0]) in target_values:
            return "equivalent", "matching_agent"
    return "ambiguous", "reference_mention_not_established"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--overrides", type=Path)
    args = parser.parse_args()
    candidates = index(read_rows(args.run / "candidates.jsonl"), lambda row: row["fact_id"])
    overrides = index(read_rows(args.overrides), lambda row: tuple(row["key"])) if args.overrides else {}
    labels = []
    for path in sorted(args.run.glob("*/*/*.json")):
        if path.name == "manifest.json":
            continue
        completion = json.loads(path.read_text())
        key = completion["key"]
        text = completion["text"].strip()
        label, reason = judge(candidates[key[0]], text)
        correction = overrides.get((key[0], text))
        if correction:
            label, reason = correction["label"], correction["reason"]
        labels.append({
            "key": key, "completion_hash": digest(completion), "label": label, "reason": reason,
            "evidence": text, "method": "manual_review" if correction else "short_answer_rules",
        })
    write_rows(args.run / "labels.jsonl", sorted(labels, key=lambda row: row["key"]))
    print(f"Labeled {len(labels)} draws")


if __name__ == "__main__":
    main()
