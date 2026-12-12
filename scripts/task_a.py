"""Freeze reviewed probes, collect unedited completions, and lock the joint pool."""

import argparse
from collections import Counter, defaultdict
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
import time

MODELS = {
    "llama": ("meta-llama/Meta-Llama-3-8B-Instruct", "8afb486c1db24fe5011ec46dfbe5b5dccdb575c2"),
    "qwen": ("Qwen/Qwen2.5-7B-Instruct", "a09a35458c702b33eeacc393d103063234e8bc28"),
}
SOURCES = ("CounterFact", "UnKEBench", "WikiBigEdit")
FACTS_PER_SOURCE = 80
TARGET_FACTS = FACTS_PER_SOURCE * len(SOURCES)
SEED = 42
DRAWS = 10
SAMPLING = {
    "do_sample": True, "temperature": 0.7, "top_p": 0.7, "top_k": 0,
    "repetition_penalty": 1.0, "max_new_tokens": 48,
}


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def read_rows(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def save(path, content, *, frozen=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        if frozen:
            try:
                os.link(temporary, path)
            except FileExistsError:
                if path.read_text() != content:
                    raise ValueError(f"Existing frozen artifact differs: {path}")
        else:
            temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def write_rows(path, rows, *, frozen=False):
    save(path, "".join(encode(row) + "\n" for row in rows), frozen=frozen)


def index(rows, key):
    result = {}
    for row in rows:
        value = key(row)
        if value in result:
            raise ValueError(f"Duplicate key: {value}")
        result[value] = row
    return result


def stable_order(row):
    return digest([SEED, row["fact_id"]]), row["fact_id"]


def normalized(value):
    return " ".join(re.findall(r"[^\W_]+", value.casefold()))


def freeze(args):
    reviews = index(read_rows(args.reviews), lambda row: (row["fact_id"], row["question"]))
    candidates = index(
        (row for path in args.candidates for row in read_rows(path)), lambda row: row["fact_id"]
    )
    dev_groups = {
        (row.get("subject_id"), row.get("relation_id"))
        for row in candidates.values() if row.get("split") == "dev"
    }
    accepted = defaultdict(list)
    rejected = []
    for fact_id, row in sorted(candidates.items()):
        question = row.get("probe_question")
        review = reviews.get((fact_id, question))
        reason = None
        if row.get("candidate_status") != "eligible":
            reason = row.get("reason", "candidate_not_verified")
        elif (not row.get("subject_id") or not row.get("relation_id")
              or not {"old", "new"}.issubset(row.get("evidence", {}))):
            reason = "missing_identity_or_evidence"
        elif row.get("source", {}).get("dataset") not in SOURCES:
            reason = "unknown_dataset"
        elif not all(normalized(row[key]) for key in ("o_old", "o_new")):
            reason = "empty_target"
        elif normalized(row["o_old"]) == normalized(row["o_new"]):
            reason = "equivalent_targets"
        elif not review or review["decision"] != "pass":
            reason = "probe_not_approved"
        else:
            for target in (row["o_old"], row["o_new"], *row.get("old_aliases", []), *row.get("new_aliases", [])):
                if normalized(target) and f" {normalized(target)} " in f" {normalized(question)} ":
                    reason = "probe_contains_target"
                    break
        if reason:
            rejected.append({"fact_id": fact_id, "reason": reason})
            continue
        group = row["subject_id"], row["relation_id"]
        split = "dev" if row.get("split") == "dev" else "full"
        accepted[group].append({**row, "split": split, "probe_review": review})

    manifest = []
    for group, rows in accepted.items():
        split = "dev" if group in dev_groups else "full"
        by_scope = defaultdict(list)
        for row in rows:
            by_scope[encode(row["time_scope"])].append(row)
        for equivalent in by_scope.values():
            representative, *duplicates = sorted(equivalent, key=stable_order)
            manifest.append({
                **representative, "split": split,
                "duplicate_ids": [row["fact_id"] for row in duplicates],
            })
            rejected.extend({
                "fact_id": row["fact_id"], "reason": "duplicate",
                "representative": representative["fact_id"],
            } for row in duplicates)

    manifest.sort(key=stable_order)
    write_rows(args.output / "candidates.jsonl", manifest, frozen=True)
    write_rows(args.output / "dev_facts.jsonl", [row for row in manifest if row["split"] == "dev"], frozen=True)
    write_rows(args.output / "rejected.jsonl", sorted(rejected, key=lambda row: row["fact_id"]), frozen=True)
    write_rows(args.output / "probe_reviews.jsonl", sorted(reviews.values(), key=lambda row: (row["fact_id"], row["question"])), frozen=True)
    print(f"Frozen {len(manifest)} candidates, {len(rejected)} rejected, hash {digest(manifest)}")


def probe(args):
    import torch
    import transformers
    from transformers import (
        AutoModelForCausalLM, AutoTokenizer, GenerationConfig, LogitsProcessorList,
        TemperatureLogitsWarper, TopPLogitsWarper,
    )

    rows = read_rows(args.manifest)
    model_id, revision = MODELS[args.model]
    tokenizer = AutoTokenizer.from_pretrained(model_id, revision=revision, cache_dir=args.cache)
    generation = GenerationConfig.from_pretrained(model_id, revision=revision, cache_dir=args.cache)
    eos_ids = generation.eos_token_id
    if isinstance(eos_ids, int):
        eos_ids = [eos_ids]
    pad_id = generation.pad_token_id
    if pad_id is None:
        pad_id = eos_ids[0]
    run = {
        "eos_ids": eos_ids, "pad_id": pad_id,
        "model": model_id, "revision": revision, "split": args.split,
        "manifest_hash": digest(rows), "sampling": SAMPLING,
        "seed": SEED, "draws": DRAWS, "dtype": "bfloat16",
        "torch": torch.__version__, "transformers": transformers.__version__,
        "cuda": torch.version.cuda, "chat_template_hash": digest(tokenizer.chat_template),
    }
    if args.batch_size > 1:
        run["batch_size"] = args.batch_size
        run["sampler"] = "per_draw_generator_top_p"
    directory = args.output / args.model / args.split
    save(directory / "manifest.json", encode(run) + "\n", frozen=True)
    jobs = []
    for row in rows:
        if row["split"] != args.split:
            continue
        for draw in range(DRAWS):
            key = [row["fact_id"], args.model, row["probe_question"], draw]
            path = directory / f"{digest(key)}.json"
            if path.exists():
                completed = json.loads(path.read_text())
                if completed["key"] != key or completed["run_hash"] != digest(run):
                    raise ValueError(f"Completion does not match the frozen run: {path}")
            else:
                jobs.append((row, draw, key, path))
    if not jobs:
        print("No remaining probe draws")
        return

    start = time.monotonic()
    model = AutoModelForCausalLM.from_pretrained(
        model_id, revision=revision, cache_dir=args.cache, torch_dtype=torch.bfloat16, device_map={"": 0},
    ).eval()
    tokenizer.padding_side = "left"
    tokenizer.pad_token_id = pad_id
    warpers = LogitsProcessorList([
        TemperatureLogitsWarper(SAMPLING["temperature"]),
        TopPLogitsWarper(SAMPLING["top_p"]),
    ])

    for offset in range(0, len(jobs), args.batch_size):
        batch = jobs[offset:offset + args.batch_size]
        payloads = [
            [{"role": "user", "content": f'{row["probe_question"]}\nAnswer briefly.'}]
            for row, _, _, _ in batch
        ]
        inputs = tokenizer.apply_chat_template(
            payloads, tokenize=True, add_generation_prompt=True, padding=True,
            return_dict=True, return_tensors="pt",
        ).to(model.device)
        seeds = [
            int(digest([SEED, row["fact_id"], model_id, revision, draw])[:16], 16)
            for row, draw, _, _ in batch
        ]
        for attempt in range(2):
            try:
                with torch.inference_mode():
                    if args.batch_size == 1:
                        torch.manual_seed(seeds[0])
                        outputs = model.generate(**inputs, **SAMPLING, pad_token_id=pad_id)
                    else:
                        generators = [torch.Generator(device=model.device).manual_seed(seed) for seed in seeds]

                        def choose_tokens(input_ids, scores):
                            probabilities = warpers(input_ids, scores).softmax(dim=-1)
                            sampled = torch.stack([
                                torch.multinomial(probability, 1, generator=generator)
                                for probability, generator in zip(probabilities, generators)
                            ])
                            return torch.full_like(scores, -torch.inf).scatter_(1, sampled, 0)

                        outputs = model.generate(
                            **inputs, do_sample=False, temperature=1.0, top_p=1.0,
                            top_k=50, repetition_penalty=1.0, pad_token_id=pad_id,
                            max_new_tokens=SAMPLING["max_new_tokens"],
                            logits_processor=LogitsProcessorList([choose_tokens]),
                        )
                break
            except RuntimeError as exc:
                failure = {
                    "keys": [job[2] for job in batch], "seeds": seeds,
                    "attempt": attempt + 1, "error": str(exc),
                }
                save(directory / "errors" / f"{time.time_ns()}.json", encode(failure) + "\n")
                if attempt:
                    raise

        for (_, _, key, path), seed, sequence in zip(
            batch, seeds, outputs[:, inputs.input_ids.shape[-1]:].tolist()
        ):
            stop = next((index for index, token in enumerate(sequence) if token in eos_ids), None)
            if stop is not None:
                sequence = sequence[:stop + 1]
            output = {
                "key": key, "seed": seed, "token_ids": sequence,
                "text": tokenizer.decode(sequence, skip_special_tokens=True),
                "stop_reason": "eos" if stop is not None else "length",
                "label": "unresolved", "run_hash": digest(run),
            }
            save(path, encode(output) + "\n", frozen=True)
    print(f"Generated {len(jobs)} draws in {time.monotonic() - start:.1f}s, peak VRAM {torch.cuda.max_memory_allocated() / 2**20:.0f} MiB")


def lock(args):
    model_filter = getattr(args, "model", None)
    required_models = (model_filter,) if model_filter else tuple(MODELS)
    threshold = getattr(args, "threshold", 0.8)
    suffix = f"_{model_filter}" if model_filter else ""
    if threshold != 0.8:
        suffix += f"_gt{threshold:g}"
    rows = read_rows(args.manifest)
    completions = {}
    known_facts = index(rows, lambda row: row["fact_id"])
    evaluated_splits = set()
    for model in required_models:
        for split in ("dev", "full"):
            directory = args.output / model / split
            path = directory / "manifest.json"
            if not path.exists():
                continue
            run = json.loads(path.read_text())
            evaluated_splits.add(split)
            if run["manifest_hash"] != digest(rows):
                raise ValueError(f"Probe manifest differs: {path}")
            for shard in directory.glob("*.json"):
                if shard == path:
                    continue
                completion = json.loads(shard.read_text())
                key = tuple(completion["key"])
                fact_id, checkpoint, question, draw = key
                fact = known_facts.get(fact_id)
                valid_key = (fact and fact["split"] == split and checkpoint == model
                             and fact["probe_question"] == question and draw in range(DRAWS))
                if not valid_key or key in completions or completion["run_hash"] != digest(run):
                    raise ValueError(f"Invalid or duplicate completion: {shard}")
                completions[key] = completion
    labels = index(
        (row for row in read_rows(args.labels) if row["key"][1] in required_models),
        lambda row: tuple(row["key"]),
    )
    for key, label in labels.items():
        if key not in completions or label.get("completion_hash") != digest(completions[key]):
            raise ValueError(f"Label does not match a completion: {key}")
        if label["label"] not in {"equivalent", "not_equivalent", "ambiguous"}:
            raise ValueError(f"Invalid judgment: {key}")
    write_rows(args.output / f"probe{suffix}.jsonl", [
        {**completions[key], **({"judgment": labels[key], "label": labels[key]["label"]} if key in labels else {})}
        for key in sorted(completions)
    ])

    eligible = defaultdict(list)
    counts = defaultdict(Counter)
    rejected = []
    for row in rows:
        if row["split"] not in evaluated_splits:
            continue
        scores = {}
        reasons = {}
        dataset = row["source"]["dataset"]
        for model in required_models:
            keys = [(row["fact_id"], model, row["probe_question"], draw) for draw in range(DRAWS)]
            outcomes = [labels.get(key, {}).get("label") for key in keys]
            resolved = sum(label in {"equivalent", "not_equivalent"} for label in outcomes)
            scores[model] = outcomes.count("equivalent") / DRAWS if resolved == DRAWS else None
            status = "probe_unresolved" if resolved != DRAWS else "pass" if scores[model] > threshold else "kconf_below_threshold"
            counts[f"{dataset}/{row['split']}/{model}"][status] += 1
            if status != "pass":
                reasons[model] = status
        if reasons:
            rejected.append({"fact_id": row["fact_id"], "split": row["split"], "checkpoint_reasons": reasons})
        elif row["split"] == "full":
            eligible[dataset].append({**row, "kconf_old": scores})

    selected = []
    for source in SOURCES:
        bucket = sorted(eligible[source], key=stable_order)
        selected.extend(bucket[:FACTS_PER_SOURCE])
    selected.sort(key=stable_order)
    write_rows(args.output / f"kconf_rejected{suffix}.jsonl", rejected)
    selected_counts = Counter(row["source"]["dataset"] for row in selected)
    summary = {
        "candidate_manifest_hash": digest(rows),
        "evaluated_splits": sorted(evaluated_splits),
        "kconf_threshold_exclusive": threshold,
        "candidate_counts_by_split": dict(Counter(row["split"] for row in rows)),
        "checkpoints_by_source_and_split": dict(counts),
        "selected_by_source": {source: selected_counts[source] for source in SOURCES},
        "joint_eligible_by_source": {source: len(eligible[source]) for source in SOURCES},
        "selected_total": len(selected),
        "target_facts": TARGET_FACTS,
        "target_per_source": FACTS_PER_SOURCE,
        "shortfall": TARGET_FACTS - len(selected),
        "shortfall_by_source": {source: FACTS_PER_SOURCE - selected_counts[source] for source in SOURCES},
        "selection_hash": digest(selected),
    }
    if model_filter:
        summary["required_checkpoint"] = model_filter
        summary["eligible_by_source"] = summary.pop("joint_eligible_by_source")
    if args.finalize:
        full_draws = {
            (row["fact_id"], model, row["probe_question"], draw)
            for row in rows if row["split"] == "full"
            for model in required_models for draw in range(DRAWS)
        }
        if not full_draws or full_draws - labels.keys():
            raise ValueError("Full pool still contains unreviewed or missing probe draws")
        write_rows(args.output / f"facts_locked{suffix}.jsonl", selected, frozen=True)
    save(args.output / f"kconf_summary{suffix}.json", encode(summary) + "\n")
    print(json.dumps(summary, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    freeze_parser = commands.add_parser("freeze")
    freeze_parser.add_argument("--candidates", nargs="+", type=Path, required=True)
    freeze_parser.add_argument("--reviews", type=Path, required=True)
    probe_parser = commands.add_parser("probe")
    probe_parser.add_argument("--model", choices=MODELS, required=True)
    probe_parser.add_argument("--split", choices=("dev", "full"), default="dev")
    probe_parser.add_argument("--cache", type=Path)
    probe_parser.add_argument("--batch-size", type=int, default=1)
    lock_parser = commands.add_parser("lock")
    lock_parser.add_argument("--labels", type=Path, required=True)
    lock_parser.add_argument("--finalize", action="store_true")
    lock_parser.add_argument("--threshold", type=float, default=0.8, help="Exclusive KConf threshold.")
    lock_parser.add_argument("--model", choices=MODELS, help="Filter on one checkpoint only.")
    for command, action in ((freeze_parser, freeze), (probe_parser, probe), (lock_parser, lock)):
        command.add_argument("--output", type=Path, required=True)
        command.set_defaults(action=action)
        if action is not freeze:
            command.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    if args.action is lock and not 0 <= args.threshold < 1:
        parser.error("--threshold must be in [0, 1)")
    if args.action is probe:
        if args.batch_size < 1:
            parser.error("--batch-size must be positive")
        with Path("/tmp/factual-fallback-task-a-gpu.lock").open("a") as gpu_lock:
            try:
                fcntl.flock(gpu_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                parser.exit(1, "Task A already has an active GPU probe process.\n")
            args.action(args)
    else:
        args.action(args)


if __name__ == "__main__":
    main()
