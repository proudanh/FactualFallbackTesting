"""Run pinned AlphaEdit with a local Wikipedia sample and one visible GPU."""

import argparse
import hashlib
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
    parser.add_argument("--records", type=Path)
    args = parser.parse_args()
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
        editor_source = editor_source.replace(
            "compute_ks(model, tok, requests, hparams, layer, context_templates).T",
            "compute_ks(model, tok, requests, hparams, layer, context_templates).T.float()",
        ).replace(
            "resid = targets / (len(hparams.layers) - i)",
            "resid = targets.float() / (len(hparams.layers) - i)",
        )
        exec(compile(editor_source, str(editor_path), "exec"), vars(editor))
        prompts = json.loads(args.long_prompts.read_text()) if args.long_prompts else None
        inputs = [Path(__file__), Path(__file__).with_name("alphaedit_checks.py"),
                  hparams, Path("data/counterfact.json"), args.sample / "manifest.json"]
        if args.projector:
            inputs.extend(sorted(args.projector.glob("*.pt")))
            inputs.append(args.projector / "manifest.json")
        if args.long_prompts:
            inputs.append(args.long_prompts)
        if args.records:
            inputs.append(args.records)
        identity = {
            "model_revision": args.snapshot.name,
            "upstream_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
            "sha256": {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in inputs},
        }
        if args.editor_seed is not None:
            identity["editor_seed"] = args.editor_seed
        editor.apply_AlphaEdit_to_model = wrap_editor(
            editor.apply_AlphaEdit_to_model, args.checks, prompts=prompts, identity=identity,
        )
        if args.records and not prompts:
            raise ValueError("External records require a prompt manifest")
        if prompts:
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
        continuation = "            cnt += 1\n            continue\n" if prompts else "            return\n"
        source = source.replace(marker, continuation + marker)
        if prompts:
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
        if {str(row["case_id"]) for row in records} != set(prompts) or len(records) != len(prompts):
            raise ValueError("External records and long prompts do not align")
        namespace["external_records"] = records
    exec(compile(source, str(entry), "exec"), namespace)


if __name__ == "__main__":
    main()
