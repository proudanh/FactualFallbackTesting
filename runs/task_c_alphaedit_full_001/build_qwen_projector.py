"""Build compact Qwen AlphaEdit projectors using the same GPU method as Llama."""
import hashlib
import json
import sys
from importlib import import_module
from pathlib import Path
from time import perf_counter

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent.parent
sys.path[:0] = [str(Path.cwd()), str(REPO / "scripts")]

from alphaedit_native import load_sample
from alphaedit_projector import digest

snapshot = Path(sys.argv[1])
sample = REPO / ".cache/alphaedit/wikipedia_20200501_en_100k"
config = ROOT / "qwen_alphaedit_1k.json"
output = ROOT / "qwen_projector"
params = json.loads(config.read_text())
metadata = {
    "config_sha256": digest(config),
    "sample_manifest_sha256": digest(sample / "manifest.json"),
    "model_revision": snapshot.name,
    "method": "symmetric_eigh_fp32_cuda",
    "builder_sha256": digest(Path(__file__)),
    "stats": {},
    "nullspace_ranks": {},
}
output.mkdir(exist_ok=True)
torch.set_num_threads(8)
data = load_sample(sample).select(range(params["mom2_n_samples"]))
stats = import_module("rome.layer_stats")
editor = import_module("AlphaEdit.AlphaEdit_main")
tally = stats.tally


def load_wikipedia(name, snapshot):
    if (name, snapshot) != ("wikipedia", "20200501.en"):
        raise ValueError("Unexpected covariance source")
    return {"train": data}


def local_tally(stat, dataset, **kwargs):
    if kwargs.get("random_sample") != 1 or kwargs.get("sample_size") != len(data):
        raise ValueError("Unexpected covariance sample selection")
    return tally(stat, dataset, **(kwargs | {"cache": None, "random_sample": None}))


stats.load_dataset = load_wikipedia
stats.tally = local_tally
model = AutoModelForCausalLM.from_pretrained(snapshot, torch_dtype=torch.bfloat16).cuda().eval()
tokenizer = AutoTokenizer.from_pretrained(snapshot)
tokenizer.pad_token = tokenizer.eos_token

for layer in params["layers"]:
    started = perf_counter()
    path = output / f"layer_{layer}.pt"
    if path.exists():
        entry = torch.load(path, weights_only=True, map_location="cpu")
        if entry["provenance"] != {key: value for key, value in metadata.items()
                                 if key not in {"stats", "nullspace_ranks"}}:
            raise ValueError(f"Projector provenance mismatch for layer {layer}")
        metadata["stats"][str(layer)] = entry["stats_sha256"]
        metadata["nullspace_ranks"][str(layer)] = entry["nullspace_rank"]
        print(f"Reusing verified projector for layer {layer}", flush=True)
        continue
    matrix = editor.get_cov(
        model, tokenizer, params["rewrite_module_tmp"].format(layer),
        params["mom2_dataset"], params["mom2_n_samples"], params["mom2_dtype"],
    )
    editor.COV_CACHE.clear()
    if not torch.isfinite(matrix).all() or not torch.equal(matrix, matrix.T):
        raise ValueError(f"Invalid symmetric covariance for layer {layer}")
    matrix_cpu = matrix.cpu()
    matrix_hash = hashlib.sha256(memoryview(matrix_cpu.numpy()).cast("B")).hexdigest()
    del matrix_cpu
    torch.cuda.empty_cache()
    try:
        values, vectors = torch.linalg.eigh(matrix)
    except torch.cuda.OutOfMemoryError:
        model.cpu()
        torch.cuda.empty_cache()
        values, vectors = torch.linalg.eigh(matrix)
    retained = values.abs() >= params["nullspace_threshold"]
    basis = vectors[:, retained].contiguous().cpu()
    count = matrix.shape[0] - basis.shape[1]
    del matrix, vectors, values, retained
    torch.cuda.empty_cache()
    if next(model.parameters()).device.type == "cpu":
        model.cuda()
    if not torch.isfinite(basis).all() or not torch.allclose(
        basis.T @ basis, torch.eye(basis.shape[1]), atol=2e-5, rtol=0
    ):
        raise ValueError(f"Invalid basis for layer {layer}")
    known_cpu_ranks = {4: 16924, 5: 17356, 6: 14486}
    print(f"Layer {layer}: nullspace rank {count}, previous CPU SVD rank "
          f"{known_cpu_ranks.get(layer)}, {perf_counter() - started:.1f}s", flush=True)
    provenance = {key: value for key, value in metadata.items()
                  if key not in {"stats", "nullspace_ranks"}}
    temporary = path.with_suffix(".partial")
    torch.save({"basis": basis, "stats_sha256": matrix_hash, "nullspace_rank": count,
                "provenance": provenance}, temporary)
    temporary.replace(path)
    metadata["stats"][str(layer)] = matrix_hash
    metadata["nullspace_ranks"][str(layer)] = count

(output / "manifest.json").write_text(json.dumps(metadata, indent=2) + "\n")
