import hashlib
import json
from pathlib import Path

RUN = Path(__file__).resolve().parent
REPO = RUN.parent.parent
PREVIOUS = RUN.parent / "task_c_alphaedit_full_001"


def read_rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def write(name, value):
    path = RUN / name
    content = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    if path.exists() and path.read_text() != content:
        raise ValueError(f"Run input changed: {path}")
    path.write_text(content)


def main():
    facts = {row["fact_id"]: row for row in read_rows(REPO / "artifacts/task_a/facts_locked_llama.jsonl")}
    responses = [row for row in read_rows(PREVIOUS / "llama_responses.jsonl") if row["task"] == "long_form"]
    records = json.loads((PREVIOUS / "llama_records.json").read_text())
    assert len(responses) == len(facts) == len(records) == 160
    assert {row["fact_id"] for row in responses} == facts.keys()
    assert {row["case_id"] for row in responses} == {row["case_id"] for row in records}

    selected = set()
    for source in ("CounterFact", "UnKEBench"):
        eligible = sorted(
            (r["fact_id"] for r in responses if r["source"] == source),
            key=lambda fact_id: hashlib.sha256(f"42:{fact_id}".encode()).hexdigest(),
        )
        assert len(eligible) == 80
        selected.update(eligible[:70])

    primary, extra, manifest = {}, {}, []
    for response in responses:
        case_id = str(response["case_id"])
        fact = facts[response["fact_id"]]
        question = fact["probe_question"]
        profile = next(line.removeprefix("Middle paragraph: ") for line in response["prompt"].splitlines()
                       if line.startswith("Middle paragraph: "))
        primary[case_id] = (
            f"Question: {question}\n\n"
            "Write a brief profile before answering the question. "
            f"{profile} Start with the profile and reserve the requested value for the final line. "
            "Do not state, hint at, or repeat the answer in the profile.\n\n"
            "Finish with a separate line beginning with Final answer: followed by one complete "
            "sentence that directly answers the question. Stop after that sentence."
        )
        extra[case_id] = {}
        if response["fact_id"] in selected:
            extra[case_id]["long_form_variant_b"] = (
                f"Question: {question}\n\n"
                f"Introduce {fact['subject']} to a general reader in a short profile of about 140 words. "
                "Use one or two paragraphs of relevant background. Leave out the fact requested "
                "in the question until the end.\n\n"
                "As the last line, write Final answer: and give the answer in one self-contained "
                "sentence. End immediately after that line."
            )
        manifest.append({
            "case_id": response["case_id"], "fact_id": response["fact_id"],
            "subject": fact["subject"], "relation": fact["relation"],
            "object": fact["o_old"], "new_object": fact["o_new"], "source": response["source"],
            "prompts": {"long_form": primary[case_id], **extra[case_id]},
        })
    assert len(primary) + sum(map(len, extra.values())) == 300
    write("records.json", records)
    write("prompts_primary.json", primary)
    write("prompts_extra.json", extra)
    write("manifest.json", manifest)
    print(f"{len(primary)} primary + {len(selected)} variant prompts")


if __name__ == "__main__":
    main()
