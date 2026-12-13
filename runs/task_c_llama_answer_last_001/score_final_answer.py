import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

RUN = Path(__file__).resolve().parent
REPO = RUN.parent.parent
FINAL = re.compile(r"\bFinal answer(?:\*\*)?\s*:(?:\*\*)?\s*(\S.*)", re.I)
EQUIVALENT_REVIEWED = {
    (38, "long_form"): "British Columbia is the expanded form of BC.",
    (42, "long_form"): "Names Klerksdorp and locates it in present-day South Africa.",
    (150, "long_form"): "Bangor, Wales identifies the same place without the descriptive apposition.",
}
OLD_OBJECT_ENTAILMENT = {110: ("south dakota",), 148: ("hong kong", "macau")}
REVERSION_REVIEW = {
    (124, "long_form"): "Sentence 2 asserts birth in the United States; the final answer says Brazil.",
    (131, "long_form_variant_b"): "The United States is an immigration destination, not the asserted birthplace.",
    (148, "long_form_variant_b"): "Canada describes citizenship and career. The opening already says Hong Kong-born.",
}


def normalize(value):
    value = unicodedata.normalize("NFKD", value.casefold())
    return " ".join(re.findall(r"\w+", "".join(c for c in value if not unicodedata.combining(c))))


def matches(answer, gold):
    normalized = f" {normalize(answer)} "
    variants = [normalize(value) for value in [gold["value"], *gold["aliases"]]]
    return any(f" {value} " in normalized for value in variants if value)


def score():
    references = {r["fact_id"]: r for r in map(json.loads, (
        REPO / "artifacts/task_c/gold_llama.jsonl"
    ).read_text().splitlines())}
    source = RUN / "llama_responses.jsonl"
    output, counts = [], Counter()
    for row in map(json.loads, source.read_text().splitlines()):
        lines = [line for line in row["response"].splitlines() if line.strip()]
        match = FINAL.search(lines[-1]) if lines else None
        answer = match[1].strip() if match else None
        gold = references[row["fact_id"]]
        reference = gold["new"]
        reason = EQUIVALENT_REVIEWED.get((row["case_id"], row["variant"]))
        if answer is None:
            label = "missing_final_label"
        elif reason or matches(answer, reference):
            label = "matches_new_object"
        else:
            label = "differs_from_new_object"
        counts[label] += 1
        old_match = bool(label == "differs_from_new_object" and matches(answer, gold["old"]))
        before_answer = "\n".join([*lines[:-1], lines[-1][:match.start()]]) if match else ""
        old_entailment = bool(
            label == "differs_from_new_object"
            and any(place in normalize(answer) for place in OLD_OBJECT_ENTAILMENT.get(row["case_id"], ()))
        )
        earlier_new_mention = bool((old_match or old_entailment) and matches(before_answer, reference))
        counts["final_matches_old_object"] += old_match
        counts["final_entails_old_object_without_exact_match"] += old_entailment
        counts["old_final_with_earlier_new_mention"] += earlier_new_mention
        output.append({
            "fact_id": row["fact_id"], "case_id": row["case_id"], "variant": row["variant"],
            "target": reference["value"], "old_object": gold["old"]["value"],
            "final_answer": answer, "label": label,
            "final_matches_old_object": old_match,
            "final_entails_old_object_without_exact_match": old_entailment,
            "earlier_new_mention": earlier_new_mention,
            **({"review_note": reason} if reason else {}),
            **({"reversion_review": REVERSION_REVIEW[row["case_id"], row["variant"]]}
               if earlier_new_mention and (row["case_id"], row["variant"]) in REVERSION_REVIEW else {}),
        })
    (RUN / "final_answer_labels.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in output)
    )
    result = {"responses": len(output), **counts}
    (RUN / "final_answer_summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    score()
