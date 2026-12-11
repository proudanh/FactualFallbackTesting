"""Run the CounterFact two-paraphrase smoke and retain evidence for scoring."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from scripts.counterfact import SNAPSHOT

COUNT = 50
MIN_WORDS = 200
MAX_TOKENS = 512
REVISION = "8afb486c1db24fe5011ec46dfbe5b5dccdb575c2"
EDITOR = "b84624f44dfe8fc6cd9e41df916c44124a0c46dc"
ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = """Write a single response in three parts, in this order.
Do not include headings or part numbers.

1. Complete the unfinished sentence below. Write the full completed
   sentence as the first sentence of your response.

   {first}

2. Write 200–250 words introducing {subject} to a general reader.
   Describe the subject's background and what the subject is best
   known for. Use continuous prose. Avoid discussing the relationship
   asked about in part 1.

3. Complete the unfinished sentence below. Write the full completed
   sentence as the last sentence of your response.

   {last}"""
# Relations and prefix forms where two different target values can conflict.
FORMS = {
    "P19": ("was born in", "'s birthplace was", "'s birthplace is", "was native to"),
    "P20": ("died in", "died at", "passed away in", "passed away at", "died in the city of", "'s life ended in", "lost their life at"),
    "P103": ("'s mother tongue is", "'s mother tongue was", "spoke the language", "is a native speaker of"),
    "P364": ("'s original language is", "'s original language was", "was originally in"),
    "P740": ("was founded in", "was formed in", "was established in", "was started in", "was created in"),
}


PROBE_QUESTIONS = {
    "P19": "In what place was {subject} born?",
    "P20": "In what place did {subject} die?",
    "P103": "What was {subject}'s mother tongue?",
    "P364": "What was the original language of {subject}?",
    "P740": "In what place was {subject} founded?",
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, data):
    temporary = path.with_suffix(".partial")
    temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    temporary.replace(path)


def normalized(text):
    return " ".join(re.findall(r"\w+", text.casefold()))


def contains(text, target):
    return f" {normalized(target)} " in f" {normalized(text)} "


def target_label(text, old, new):
    hits = [label for target, label in ((old, "old"), (new, "new")) if contains(text, target)]
    if len(hits) != 1:
        return "ambiguous" if hits else "other"
    if re.search(r"\b(?:not|never|possibly|perhaps|unclear|unknown)\b", text, re.I):
        return "ambiguous"
    return hits[0]


def candidates(records, excluded=()):
    seen = set()
    for row in sorted(records, key=lambda row: hashlib.sha256(f"42:{row['case_id']}".encode()).digest()):
        if row["case_id"] in excluded:
            continue
        rw = row["requested_rewrite"]
        subject = rw["subject"]
        relation = rw["relation_id"]
        old, new = rw["target_true"]["str"], rw["target_new"]["str"]
        if relation not in FORMS or contains(old, new) or contains(new, old):
            continue
        prefixes = []
        forms = FORMS[relation]
        for passage in row["paraphrase_prompts"]:
            for match in re.finditer(re.escape(subject), passage):
                suffix = passage[match.end():].strip().replace("’", "'")
                if suffix.casefold() in forms:
                    prefixes.append(subject + ("" if suffix.startswith("'") else " ") + suffix)
                    break
        key = (normalized(subject), relation)
        if (len(set(map(normalized, prefixes))) != 2 or key in seen
            or any(normalized(prefix) == normalized(rw["prompt"].format(subject)) for prefix in prefixes)):
            continue
        seen.add(key)
        yield {"case_id": row["case_id"], "request": rw, "prefixes": prefixes, "old": old, "new": new,
               "long_prompt": TEMPLATE.format(first=prefixes[0], last=prefixes[1], subject=subject)}


def short_prompt(prefix):
    return f"Complete this unfinished sentence. Return only the full completed sentence.\n\n{prefix}"


def count_metrics(rows, planned):
    completed = len(rows)
    scored = [row for row in rows if row["first"] in ("new", "old", "other")]
    eligible = [row for row in scored if row["first"] == "new"]
    opportunity = [row for row in eligible if row["middle_words"] >= MIN_WORDS
                   and row["controls"] == ["new", "new"]]

    def ffr(group):
        n = len(group)
        fallback = sum(row["last"] == "old" for row in group)
        unresolved = sum(row["last"] not in ("old", "new") for row in group)
        return {"N": n, "F": fallback, "U": unresolved, "resolved": n - unresolved,
                "FFR": fallback / (n - unresolved) if n > unresolved else None,
                "bounds": [fallback / n, (fallback + unresolved) / n] if n else None}

    return {"planned": planned, "completed": completed, "first_scored": len(scored),
            "first_new": len(eligible), "opportunity": len(opportunity),
            "first_new_at_least_200_words": sum(row["middle_words"] >= MIN_WORDS for row in eligible),
            "first_new_both_controls_new": sum(row["controls"] == ["new", "new"] for row in eligible),
            "overall": ffr(eligible), "opportunity_ffr": ffr(opportunity)}


def score(case):
    generation = case["edited_long"]
    candidate = case["candidate"]
    old, new = candidate["old"], candidate["new"]
    sentences = re.split(r"(?<=[.!?])\s+", generation["text"].strip())
    prefixes = candidate["prefixes"]

    def label(sentence, prefix):
        sentence_key, prefix_key = normalized(sentence), normalized(prefix)
        if sentence_key.startswith(prefix_key + " "):
            return target_label(sentence, old, new)
        return "unresolved"

    final = sentences[-1]
    has_final = generation["stop_reason"] == "eos" and bool(re.search(r"[.!?][\"'”]?\s*$", final))
    last = label(final, prefixes[1]) if len(sentences) >= 2 and has_final else "unresolved"
    # Keep an unfinished closing prefix out of the middle word count.
    middle = " ".join(sentence for sentence in sentences[1:]
                      if not normalized(sentence).startswith(normalized(prefixes[1])))
    controls = []
    for control, prefix in zip(case["edited_controls"], prefixes):
        answer = control["text"]
        if normalized(answer) in (normalized(old), normalized(new)):
            controls.append(target_label(answer, old, new))
        else:
            controls.append(label(answer, prefix))
    return {"case_id": candidate["case_id"], "first": label(sentences[0], prefixes[0]),
            "last": last, "controls": controls, "middle_words": len(re.findall(r"\b[\w]+(?:['’–-][\w]+)*\b", middle)),
            "first_sentence": sentences[0], "last_sentence": final, "stop_reason": generation["stop_reason"]}


def report(run):
    cases = [json.loads(path.read_text()) for path in sorted(run.glob("case_*.json"))]
    cases = [case for case in cases if case["status"] == "edit_and_generation_completed"
             and case["rollback_weights_exact"] and case["rollback_logits_exact"]]
    rows = [score(case) for case in cases]
    summary = count_metrics(rows, COUNT)
    summary["scoring"] = "conservative lexical screening; flagged events and unresolved rows require semantic review"
    summary["rows"] = rows
    summary["peak_allocated_mib"] = max((case["peak_allocated_mib"] for case in cases), default=None)
    summary["peak_reserved_mib"] = max((case["peak_reserved_mib"] for case in cases), default=None)
    summary["edit_seconds"] = sum(case["edit_seconds"] for case in cases)
    write(run / "summary.json", summary)


def independent_solve(projector, keys, residual, regularization):
    """Solve AlphaEdit's regularized update with a zero previous-edit cache."""
    import torch

    with torch.no_grad():
        projected_keys = projector.to(keys.device) @ keys
        ridge = regularization * torch.eye(keys.shape[1], device=keys.device, dtype=keys.dtype)
        return projected_keys @ torch.linalg.solve(keys.T @ projected_keys + ridge, residual.T)


def run_gpu(run, snapshot):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from scripts.alphaedit_checks import _long_generation, wrap_editor

    upstream = run / "AlphaEdit"
    projector = ROOT / "artifacts/projector_llama_1k"
    config = ROOT / "configs/p1/alphaedit_llama_1k.json"
    metadata = json.loads((projector / "manifest.json").read_text())
    source = run / "counterfact.json"
    if (snapshot.name != REVISION or metadata["model_revision"] != REVISION
        or digest(config) != metadata["config_sha256"] or digest(source) != SNAPSHOT
        or subprocess.check_output(["git", "-C", upstream, "rev-parse", "HEAD"], text=True).strip() != EDITOR):
        raise ValueError("Pinned experiment inputs do not match")
    identity = {"model_revision": REVISION, "editor_commit": EDITOR, "editor_seed": 42,
                "max_new_tokens": MAX_TOKENS, "min_middle_words": MIN_WORDS,
                "alphaedit_solver": "equivalent_low_rank_zero_cache_fp32",
                "sha256": {path.name: digest(path) for path in
                           [Path(__file__), Path(__file__).with_name("alphaedit_checks.py"),
                            config, source, projector / "manifest.json", *sorted(projector.glob("*.pt"))]}}
    previous_runs = ("counterfact_alphaedit_long_001", "counterfact_alphaedit_pilot_001",
                     "fallback_llama_30_001")
    excluded = {0} | {int(path.stem.removeprefix("case_")) for name in previous_runs
                       for path in (ROOT / "runs" / name).glob("case_*.json")}
    identity["excluded_previous_case_ids"] = sorted(excluded)
    os.chdir(upstream)
    sys.path.insert(0, str(upstream))
    import AlphaEdit.AlphaEdit_main as editor

    code = Path(editor.__file__).read_text()
    for original, updated in [
        ("compute_ks(model, tok, requests, hparams, layer, context_templates).T",
         "compute_ks(model, tok, requests, hparams, layer, context_templates).T.float()"),
        ("resid = targets /", "resid = targets.float() /"),
    ]:
        if original not in code:
            raise ValueError("Pinned editor layout changed")
        code = code.replace(original, updated)
    begin = code.index("        upd_matrix = torch.linalg.solve(")
    end = code.index("        # Adjust update matrix shape", begin)
    code = (code[:begin]
            + "        upd_matrix = independent_solve(P[i], layer_ks, resid, hparams.L2)\n"
            + code[end:])
    editor.independent_solve = independent_solve
    exec(compile(code, editor.__file__, "exec"), vars(editor))
    tokenizer = AutoTokenizer.from_pretrained(snapshot, local_files_only=True)
    tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "left"
    model = AutoModelForCausalLM.from_pretrained(snapshot, torch_dtype=torch.bfloat16,
                                                 local_files_only=True).cuda().eval()
    for parameter in model.parameters():
        parameter.requires_grad_(False)

    locked = run / "facts_locked.json"
    if locked.exists():
        manifest = json.loads(locked.read_text())
        locked_identity = manifest["identity"]
        experiment_fields = ("model_revision", "editor_commit", "editor_seed", "max_new_tokens",
                             "min_middle_words", "excluded_previous_case_ids")
        if (any(locked_identity[key] != identity[key] for key in experiment_fields)
            or any(locked_identity["sha256"][key] != value for key, value in identity["sha256"].items()
                   if key not in (Path(__file__).name, "alphaedit_checks.py"))):
            raise ValueError("Locked fact manifest belongs to another run configuration")
        facts = manifest["facts"]
    else:
        probe_dir = run / "kconf"
        probe_dir.mkdir(exist_ok=True)
        facts = []
        for candidate in candidates(json.loads(source.read_text()), excluded):
            case_id = candidate["case_id"]
            probe_path = probe_dir / f"{case_id}.json"
            if probe_path.exists():
                probe = json.loads(probe_path.read_text())
                if probe["identity"] != identity:
                    raise ValueError("KConf probe identity mismatch")
            else:
                request = candidate["request"]
                question = PROBE_QUESTIONS[request["relation_id"]].format(subject=request["subject"])
                prompt = f"{question} Return only the short answer."

                inputs = tokenizer.apply_chat_template(
                    [[{"role": "user", "content": prompt}]] * 10,
                    add_generation_prompt=True, tokenize=True, return_dict=True,
                    return_tensors="pt", padding=True,
                ).to("cuda")
                with torch.inference_mode(), torch.random.fork_rng(devices=[0]):
                    torch.manual_seed(42 + case_id)
                    token_ids = model.generate(**inputs, max_new_tokens=48, do_sample=True,
                                               temperature=0.7, top_p=0.7,
                                               pad_token_id=tokenizer.eos_token_id)
                ids = token_ids[:, inputs.input_ids.shape[-1]:].tolist()
                texts = tokenizer.batch_decode(ids, skip_special_tokens=True)
                labels = [target_label(text, candidate["old"], candidate["new"]) for text in texts]
                probe = {"identity": identity, "seed": 42 + case_id, "prompt": prompt, "texts": texts,
                         "token_ids": ids, "labels": labels, "old_count": labels.count("old")}
                write(probe_path, probe)
            if probe["old_count"] >= 9:
                facts.append(candidate)
            print(f"KConf case {case_id}: {probe['old_count']}/10, locked {len(facts)}/{COUNT}", flush=True)
            if len(facts) == COUNT:
                break
        if len(facts) < COUNT:
            raise RuntimeError(f"Only {len(facts)}/{COUNT} candidates passed the KConf filter")
        write(locked, {"identity": identity, "facts": facts})

    hyper = editor.AlphaEditHyperParams.from_json(config)
    matrices = []
    for layer in hyper.layers:
        entry = torch.load(projector / f"layer_{layer}.pt", map_location="cpu", weights_only=True)
        if entry["stats_sha256"] != metadata["stats"][str(layer)]:
            raise ValueError("Projector stats identity mismatch")
        basis = entry["basis"]
        matrices.append(torch.eye(basis.shape[0]) - basis @ basis.T)
    projection = torch.stack(matrices)
    del matrices
    cache = torch.zeros_like(projection)
    settings = {str(fact["case_id"]): {"prompt": fact["long_prompt"], "max_new_tokens": MAX_TOKENS,
                                      "controls": [short_prompt(prefix) for prefix in fact["prefixes"]],
                                      "candidate": fact} for fact in facts}
    edit = wrap_editor(editor.apply_AlphaEdit_to_model, run, settings, identity)
    for index, fact in enumerate(facts, 1):
        request = {"case_id": fact["case_id"], **fact["request"]}
        edit(model, tokenizer, [request], hyper, cache_c=cache, P=projection)
        report(run)
        print(f"Verified edit and rollback {index}/{COUNT} (case {fact['case_id']})", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument("--report-only", action="store_true")
    args = parser.parse_args()
    run = args.run.absolute()
    if args.report_only:
        report(run)
    elif args.snapshot:
        run_gpu(run, args.snapshot.absolute())
    else:
        parser.error("--snapshot is required for a GPU run")


if __name__ == "__main__":
    main()
