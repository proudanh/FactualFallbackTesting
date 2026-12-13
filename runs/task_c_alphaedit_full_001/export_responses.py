"""Validate AlphaEdit shards against the Task C manifest and export JSONL."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent.parent
TASKS = {"long_form", "cot", "rewrite_qa", "paraphrase_qa", "locality"}


def write_jsonl(path, rows):
    temporary = path.with_suffix(".partial")
    temporary.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))
    temporary.replace(path)


def export(checkpoint):
    manifest_path = REPO / "artifacts" / "task_c" / f"prompts_{checkpoint}.jsonl"
    manifest = {
        row["fact_id"]: row
        for row in map(json.loads, manifest_path.read_text().splitlines())
    }
    config = (REPO / "configs" / "p1" / "alphaedit_llama_1k.json"
              if checkpoint == "llama" else ROOT / "qwen_alphaedit_1k.json")
    config_hash = hashlib.sha256(config.read_bytes()).hexdigest()
    responses = []
    observed = set()
    for shard in sorted((ROOT / checkpoint).glob("case_*.json"), key=lambda p: int(p.stem[5:])):
        case = json.loads(shard.read_text())
        if case["status"] != "edit_and_generation_completed":
            continue
        fact_id = case["fact_id"]
        assert fact_id not in observed, shard
        observed.add(fact_id)
        expected = manifest[fact_id]
        identity = case["run_identity"]
        assert identity["model_revision"] == expected["revision"], shard
        assert identity["sha256"][config.name] == config_hash, shard
        assert case["rollback_weights_exact"] and case["rollback_logits_exact"], shard
        assert case["long_prompt"] == expected["prompts"]["long_form"], shard
        assert case["pilot_prompts"] == {
            task: prompt for task, prompt in expected["prompts"].items() if task != "long_form"
        }, shard
        outputs = {"long_form": case["edited_long"], **case["edited_pilot"]}
        assert outputs.keys() == TASKS, shard
        for task, response in outputs.items():
            assert response["token_ids"], (shard, task)
            responses.append({
                "checkpoint": checkpoint,
                "revision": expected["revision"],
                "editor": "alphaedit",
                "config_sha256": config_hash,
                "fact_id": fact_id,
                "case_id": case["case_id"],
                "source": expected["source"],
                "relation_id": expected["relation_id"],
                "task": task,
                "prompt": expected["prompts"][task],
                "case_artifact": str(shard.relative_to(ROOT)),
                **response,
            })
    path = ROOT / f"{checkpoint}_responses.jsonl"
    write_jsonl(path, responses)
    print(f"{path}: {len(responses)}/{len(manifest) * len(TASKS)}")
    return observed == manifest.keys()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkpoints", nargs="+", choices=["llama", "qwen"])
    args = parser.parse_args()
    completed = [export(checkpoint) for checkpoint in args.checkpoints]
    raise SystemExit(0 if all(completed) else 1)
