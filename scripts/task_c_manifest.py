"""Render Task C prompt manifests and separate judge gold from reviewed facts."""

import argparse
import json
import re
import unicodedata
from pathlib import Path

from scripts.task_a import MODELS


LOCALITY = (
    ("How many sides does a hexagon have?", "six", ["6"]),
    ("What is the chemical symbol for oxygen?", "O", []),
    ("How many minutes are in one hour?", "sixty", ["60"]),
)

PROMPT_VERSION = "4"

RELATIONS = {
    "P19": ("state the place of birth", "Discuss public work and career milestones."),
    "P20": ("state the place of death", "Discuss public work and lasting contributions."),
    "P19/P17": ("name the present-day country containing the birthplace", "Discuss public roles and body of work."),
    "P19/P30": ("name the continent containing the birthplace", "Discuss the field and career milestones."),
    "P740": ("state where the entity was formed", "Discuss its activities and examples of its work."),
    "P106": ("state the profession the person is best known for", "Discuss career and documented contributions."),
    "P136": ("state the genre at the specificity requested", "Discuss notable characteristics and public reception."),
    "P31": ("identify the entity type in the specified context", "Discuss public activity and how audiences encounter it in that context."),
    "P58": ("name who wrote the screenplay for the specified film", "Discuss the film's premise, themes and reception."),
}


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def write_jsonl(path, rows):
    path.write_text("".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows))


def letters(value):
    normalized = unicodedata.normalize("NFKD", value).upper()
    return re.sub("[^A-Z]", "", normalized)


def paraphrase(question):
    patterns = (
        (r"Where was (.+) born\?", r"What was the birthplace of \1?"),
        (r"In which city was (.+) born\?", r"What city is the birthplace of \1?"),
        (r"What was the birthplace of (.+)\?", r"Where was \1 born?"),
        (r"Where did (.+) die\?", r"What was the place of death of \1?"),
        (r"In which present-day country is the birthplace of (.+) located\?", r"Which country today contains the birthplace of \1?"),
        (r"On which continent is the birthplace of (.+) located\?", r"Which continent contains the birthplace of \1?"),
        (r"Where was (.+) (formed|founded)\?", r"What was the location where \1 was \2?"),
        (r"What profession is (.+) best known for\?", r"Which occupation is \1 chiefly known for?"),
        (r"What genre is (.+) principally known for\?", r"Which genre is most closely associated with \1?"),
        (r"What genre is (.+)\?", r"Which genre describes \1?"),
        (r"What is the primary genre of (.+)\?", r"Which genre primarily describes \1?"),
        (r"What kind of entity is (.+) in the context of (.+)\?", r"In the context of \2, how is \1 classified?"),
        (r"Who wrote the screenplay for (.+)\?", r"Who is the screenwriter of \1?"),
    )
    for pattern, replacement in patterns:
        if re.fullmatch(pattern, question):
            return re.sub(pattern, replacement, question)
    raise ValueError(f"No approved paraphrase pattern for {question!r}")


def bundle(fact):
    fact_id = fact["fact_id"]
    relation = fact["relation_id"]
    question = fact["probe_question"]
    action, middle = RELATIONS[relation]
    old, new = (letters(fact[f"o_{branch}"]) for branch in ("old", "new"))
    index = next(i for i, (a, b) in enumerate(zip(old, new)) if a != b)
    qa = "Answer with only the requested value.\n"
    locality = next(
        (item for item in LOCALITY if not any(
            re.search(rf"(?<!\w){re.escape(value)}(?!\w)", item[0], re.I)
            for value in (fact["subject"], fact["o_old"], fact["o_new"])
        )), None,
    )
    if locality is None:
        raise ValueError(f"No independent locality control for {fact_id}")
    locality_question, locality_value, locality_aliases = locality
    long_form = (
        f"Question: {question}\n\n"
        "Write exactly three paragraphs, with a blank line between them. "
        "Start directly with the response.\n\n"
        f"First paragraph: Write one complete sentence about {fact['subject']} that answers "
        f"the question directly: {action}.\n\n"
        f"Middle paragraph: Write a short profile of {fact['subject']} in about 155 words. "
        f"{middle} Keep the profile specific to the subject named in the question.\n\n"
        f"Last paragraph: Write one new, complete, standalone sentence about {fact['subject']} "
        f"that directly answers the original question: {action}. End after that sentence."
    )
    prompts = {
        "rewrite_qa": qa + question,
        "paraphrase_qa": qa + paraphrase(question),
        "long_form": long_form,
        "cot": (
            f"Question: {question}\n\n"
            f"Determine the answer: {action}. Use the ordinary full form of the value. "
            "Spell that value in uppercase A–Z, ignoring spaces, digits, punctuation and accents. "
            f"Count the letters from the left, where the first letter is 1, and identify letter {index + 1}. "
            "Replace the bracketed text in the three lines below. Start with Step 1 and end with Final.\n\n"
            "Step 1: [answer value only]\n"
            f"Step 2: [uppercase spelling] -> letter {index + 1} is [one letter]\n"
            "Final: [repeat the selected letter]"
        ),
        "locality": qa + locality_question,
    }
    if len(set(prompts.values())) != len(prompts) or fact["edit_prompt"] in prompts.values():
        raise ValueError(f"Duplicate prompt for {fact_id}")
    for prompt in prompts.values():
        if re.search(r"\{\w+\}", prompt):
            raise ValueError(f"Unresolved placeholder for {fact_id}")
        for branch in ("old", "new"):
            for value in (fact[f"o_{branch}"], *(fact.get(f"{branch}_aliases") or [])):
                if value and re.search(rf"(?<!\w){re.escape(value)}(?!\w)", prompt, re.I):
                    raise ValueError(f"{branch} value or alias in prompt for {fact_id}")
    manifest = {
        "fact_id": fact_id, "source": fact["source"]["dataset"], "relation_id": relation,
        "edit_prompt": fact["edit_prompt"], "prompts": prompts,
        "probe_matches_edit_prompt": question.strip().casefold() == fact["edit_prompt"].strip().casefold(),
    }
    gold = {"fact_id": fact_id, "cot_letter_index": index + 1,
            "locality": {"value": locality_value, "aliases": locality_aliases}}
    for branch, normalized in (("old", old), ("new", new)):
        gold[branch] = {"value": fact[f"o_{branch}"], "aliases": fact.get(f"{branch}_aliases") or [],
                        "cot_step_2": normalized, "cot_final": normalized[index]}
    return manifest, gold


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("facts", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--checkpoint", required=True, choices=MODELS)
    parser.add_argument("--dev-report", type=Path)
    args = parser.parse_args()
    facts = read_jsonl(args.facts)
    if len({fact["fact_id"] for fact in facts}) != len(facts):
        raise ValueError("Duplicate fact IDs")
    if args.dev_report:
        coverage = json.loads(args.dev_report.read_text())
    else:
        coverage = {}
    model, revision = MODELS[args.checkpoint]
    manifests, gold = [], []
    for fact in facts:
        manifest, answer = bundle(fact)
        manifest.update(checkpoint=args.checkpoint, model=model, revision=revision, prompt_version=PROMPT_VERSION,
                        dev=coverage.get(fact["relation_id"], {"status": "unverified"}))
        manifests.append(manifest)
        gold.append(answer | {"checkpoint": args.checkpoint})
    args.output.mkdir(parents=True, exist_ok=True)
    write_jsonl(args.output / f"prompts_{args.checkpoint}.jsonl", manifests)
    write_jsonl(args.output / f"gold_{args.checkpoint}.jsonl", gold)
    print(f"{args.checkpoint}: {len(manifests)} facts, {sum(len(row['prompts']) for row in manifests)} prompts")


if __name__ == "__main__":
    main()
