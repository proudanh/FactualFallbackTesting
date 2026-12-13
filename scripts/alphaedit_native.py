"""Run pinned AlphaEdit with a local Wikipedia sample and one visible GPU."""

import argparse
import hashlib
import importlib
import json
from pathlib import Path
import sys
import subprocess

from datasets import Dataset, concatenate_datasets
import pyarrow.parquet as pq


def load_sample(directory):
    manifest = json.loads((directory / "manifest.json").read_text())
    if manifest["sample_size"] != 100_000 or manifest["seed"] != 1:
        raise ValueError("Unexpected AlphaEdit sampling configuration")
    shards = [Dataset(pq.read_table(path, columns=["text", "sample_rank"]))
              for path in sorted(directory.glob("group_*.parquet"))]
    data = concatenate_datasets(shards).sort("sample_rank")
    if data["sample_rank"] != list(range(manifest["sample_size"])):
        raise ValueError("Sample must contain every rank exactly once")
    return data.remove_columns("sample_rank")


def enable_overtone(config):
    from overtone import overtone_loss

    options = json.loads(config.read_text())
    if options.keys() != {"mixing", "filter_std", "epsilon"}:
        raise ValueError("Expected mixing, filter_std and epsilon in OVERTONE config")
    module = importlib.import_module("AlphaEdit.compute_z")
    path = Path(module.__file__)
    source = path.read_text()
    logits = "log_probs = torch.log_softmax(ln_f(full_repr) @ lm_w.to(full_repr.device) + lm_b.to(full_repr.device), dim=2)"
    reduction = "nll_loss = nll_loss_each.mean()"
    if source.count(logits) != 1 or source.count(reduction) != 1:
        raise ValueError("Pinned AlphaEdit optimization layout changed")
    source = source.replace(logits, """rewrite_logits = ln_f(full_repr) @ lm_w.to(full_repr.device) + lm_b.to(full_repr.device)
        log_probs = torch.log_softmax(rewrite_logits, dim=2)""")
    source = source.replace(reduction, """positions = rewriting_targets.to(rewrite_logits.device) != -100
        token_losses = overtone_loss(
            rewrite_logits[positions], rewriting_targets.to(rewrite_logits.device)[positions],
            **overtone_options,
        )
        nll_loss = token_losses.mean()
        print(f"OVERTONE: active_tokens={token_losses.numel()}, objective={nll_loss.item():.6f}")""")
    module.overtone_loss = overtone_loss
    module.overtone_options = options
    exec(compile(source, str(path), "exec"), vars(module))
    return options



def enable_independent_rank_one(source):
    dense_solve = """        upd_matrix = torch.linalg.solve(
                P[i,:,:].cuda() @ (layer_ks @ layer_ks.T + cache_c[i,:,:].cuda()) + hparams.L2*torch.eye(layer_ks.shape[0], dtype=torch.float,device="cuda"), P[i,:,:].cuda() @ layer_ks @ resid.T
        )
"""
    update_cache = """    for i, layer in enumerate(hparams.layers):
        layer_ks = compute_ks(model, tok, requests, hparams, layer, context_templates).T
        cache_c[i,:,:] += layer_ks.cpu() @ layer_ks.cpu().T
"""
    if source.count(dense_solve) != 1 or source.count(update_cache) != 1:
        raise ValueError("Pinned AlphaEdit solve layout changed")
    rank_one = """        if layer_ks.shape[1] != 1 or hparams.L2 <= 0 or torch.count_nonzero(cache_c[i]):
            raise ValueError("Rank-one solve requires one key, positive L2 and an empty cache")
        # (L2 I + (P k) k.T)^(-1) (P k) = (P k) / (L2 + k.T P k).
        with torch.no_grad():
            projected_key = P[i].cuda() @ layer_ks
            denominator = hparams.L2 + (layer_ks.T @ projected_key).squeeze()
            upd_matrix = (projected_key / denominator) @ resid.T
"""
    return source.replace(dense_solve, rank_one).replace(update_cache, "")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("sample", type=Path)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--cases", type=int, default=1)
    parser.add_argument("--hparams", type=Path)
    parser.add_argument("--checks", type=Path)
    parser.add_argument("--projector", type=Path)
    parser.add_argument("--long-prompts", type=Path)
    parser.add_argument("--editor-seed", type=int)
    parser.add_argument("--independent-rank-one", action="store_true")
    parser.add_argument("--records", type=Path)
    parser.add_argument("--pilot-prompts", type=Path)
    parser.add_argument("--overtone", type=Path)
    parser.add_argument("--delta-only", action="store_true")
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--edited-only", action="store_true")
    args = parser.parse_args()
    if args.edited_only and not (args.checks and args.long_prompts):
        parser.error("--edited-only requires --checks and --long-prompts")
    if args.delta_only and not (args.checks and args.records) or args.delta_only and args.long_prompts:
        parser.error("--delta-only requires --checks and --records and runs without generation prompts")
    if args.independent_rank_one and not args.checks:
        parser.error("--independent-rank-one requires --checks for rollback between edits")
    if args.overtone and not args.checks:
        parser.error("--overtone requires --checks")
    if args.pilot_prompts and not (args.checks and args.long_prompts):
        parser.error("--pilot-prompts requires --checks and --long-prompts")
    if args.baseline and not args.pilot_prompts:
        parser.error("--baseline requires --pilot-prompts and --long-prompts")
    hparams = args.hparams.resolve() if args.hparams else Path("hparams/AlphaEdit/Llama3-8B.json")
    sample_size = json.loads(hparams.read_text())["mom2_n_samples"]
    data = load_sample(args.sample)
    if not 1 <= sample_size <= len(data):
        raise ValueError("Invalid covariance sample size")
    data = data.select(range(sample_size))
    sys.path.insert(0, str(Path.cwd()))
    import rome.layer_stats as layer_stats

    original_tally = layer_stats.tally

    def load_wikipedia(name, config):
        if (name, config) != ("wikipedia", "20200501.en"):
            raise ValueError(f"Unexpected statistics dataset: {(name, config)}")
        return {"train": data}

    def tally(stat, dataset, **kwargs):
        if dataset is not None:
            if kwargs.get("random_sample") != 1 or len(dataset) != sample_size or kwargs.get("sample_size") != sample_size:
                raise ValueError("Upstream sampling parameters changed")
            kwargs["random_sample"] = None
        return original_tally(stat, dataset, **kwargs)

    layer_stats.load_dataset = load_wikipedia
    layer_stats.tally = tally
    entry = Path("experiments/evaluate.py")
    source = entry.read_text()
    device_line = 'os.environ["CUDA_VISIBLE_DEVICES"] = "1"'
    loader = "from_pretrained(model_name).cuda()"
    save_projector = '        torch.save(P, "null_space_project.pt")\n'
    if any(source.count(fragment) != 1 for fragment in (device_line, loader, save_projector)):
        raise ValueError("Pinned upstream entry point layout changed")
    source = source.replace(device_line, "").replace(
        loader, "from_pretrained(model_name, torch_dtype=torch.bfloat16).cuda()",
    )
    source = source.replace(save_projector, "")
    source = source.replace('"Llama3-8B","phi-1.5"', '"Llama3-8B","phi-1.5","Qwen2.5-7B"')
    sys.argv = [
        str(entry), "--alg_name", "AlphaEdit", "--model_name", str(args.snapshot),
        "--hparams_fname", str(hparams.resolve()), "--ds_name", "cf",
        "--dataset_size_limit", str(args.cases), "--num_edits", "1",
        "--skip_generation_tests", "--conserve_memory",
    ]
    if args.projector:
        from alphaedit_projector import digest

        metadata = json.loads((args.projector / "manifest.json").read_text())
        if (
            metadata["config_sha256"] != digest(hparams)
            or metadata["sample_manifest_sha256"] != digest(args.sample / "manifest.json")
            or metadata["model_revision"] != args.snapshot.name
        ):
            raise ValueError("Projector cache identity mismatch")
        project_line = "            P[i,:,:] = get_project(model,tok,layer,hparams)"
        if source.count(project_line) != 1:
            raise ValueError("Pinned projector call changed")
        source = source.replace(project_line, "            P[i,:,:] = cached_project(layer)")

        def cached_project(layer):
            import torch

            entry = torch.load(args.projector / f"layer_{layer}.pt", weights_only=True, map_location="cpu")
            if entry["stats_sha256"] != metadata["stats"][str(layer)]:
                raise ValueError(f"Projector stats hash mismatch for layer {layer}")
            basis = entry["basis"]
            return torch.eye(basis.shape[0]) - basis @ basis.T
    else:
        cached_project = None
    if args.checks:
        from alphaedit_checks import wrap_editor
        import AlphaEdit.AlphaEdit_main as editor

        editor_path = Path(editor.__file__)
        editor_source = editor_path.read_text()
        for expression in (
            "compute_ks(model, tok, requests, hparams, layer, context_templates).T",
            "resid = targets / (len(hparams.layers) - i)",
        ):
            if expression not in editor_source:
                raise ValueError("Pinned editor layout changed")
        if args.independent_rank_one:
            editor_source = enable_independent_rank_one(editor_source)
        editor_source = editor_source.replace(
            "compute_ks(model, tok, requests, hparams, layer, context_templates).T",
            "compute_ks(model, tok, requests, hparams, layer, context_templates).T.float()",
        ).replace(
            "resid = targets / (len(hparams.layers) - i)",
            "resid = targets.float() / (len(hparams.layers) - i)",
        )
        if args.overtone:
            enable_overtone(args.overtone)
        exec(compile(editor_source, str(editor_path), "exec"), vars(editor))
        prompts = json.loads(args.long_prompts.read_text()) if args.long_prompts else None
        inputs = [Path(__file__), Path(__file__).with_name("alphaedit_checks.py"),
                  hparams, Path("data/counterfact.json"), args.sample / "manifest.json"]
        if args.delta_only:
            inputs.append(Path(__file__).with_name("edit_delta.py"))
        if args.overtone:
            inputs.extend([args.overtone, Path(__file__).with_name("overtone.py")])
        if args.projector:
            inputs.extend(sorted(args.projector.glob("*.pt")))
            inputs.append(args.projector / "manifest.json")
        if args.long_prompts:
            inputs.append(args.long_prompts)
        if args.records:
            inputs.append(args.records)
        pilot_prompts = None
        if args.pilot_prompts:
            pilot_prompts = json.loads(args.pilot_prompts.read_text())
            if pilot_prompts.keys() != prompts.keys():
                raise ValueError("Pilot and long-form case IDs do not align")
            inputs.append(args.pilot_prompts)
        if args.baseline:
            inputs.append(args.baseline / "prompts.json")
        identity = {
            "model_revision": args.snapshot.name,
            "upstream_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
            "sha256": {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in inputs},
        }
        if args.editor_seed is not None:
            identity["editor_seed"] = args.editor_seed
        if args.edited_only:
            identity["edited_only"] = True
        if args.independent_rank_one:
            identity["solve"] = "independent_rank_one_fp32"
        editor.apply_AlphaEdit_to_model = wrap_editor(
            editor.apply_AlphaEdit_to_model, args.checks, prompts=prompts, identity=identity,
            pilot_prompts=pilot_prompts, delta_only=args.delta_only, baseline=args.baseline, edited_only=args.edited_only,
        )
        if args.records and not (prompts or args.delta_only):
            raise ValueError("External records require a prompt manifest")
        if prompts or args.delta_only:
            dataset_line = "    ds = ds_class(DATA_DIR, tok=tok, size=dataset_size_limit)"
            if source.count(dataset_line) != 1:
                raise ValueError("Pinned dataset entry point changed")
            source = source.replace(
                dataset_line,
                "    ds = external_records" if args.records else
                "    ds = [row for row in ds_class(DATA_DIR, tok=tok)"
                " if str(row['case_id']) in long_prompts]",
            )
        marker = '        elif alg_name == "MEMIT_prune":'
        if source.count(marker) != 1:
            raise ValueError("Pinned upstream edit return point changed")
        continuation = "            cnt += 1\n            continue\n" if (prompts or args.delta_only) else "            return\n"
        source = source.replace(marker, continuation + marker)
        if prompts or args.delta_only:
            post_eval = "    start = time()\n    gen_test_vars = [snips, vec]"
            if source.count(post_eval) != 1:
                raise ValueError("Pinned upstream post-evaluation entry point changed")
            source = source.replace(post_eval, "    return\n" + post_eval)
    print(f"Upstream args: {sys.argv}", flush=True)
    namespace = {"__name__": "__main__", "__file__": str(entry), "cached_project": cached_project}
    if args.long_prompts:
        namespace["long_prompts"] = prompts
    if args.records:
        records = json.loads(args.records.read_text())
        case_ids = {str(row["case_id"]) for row in records}
        if len(case_ids) != len(records) or (prompts and case_ids != set(prompts)):
            raise ValueError("External records and long prompts do not align")
        namespace["external_records"] = records
    exec(compile(source, str(entry), "exec"), namespace)


if __name__ == "__main__":
    main()
