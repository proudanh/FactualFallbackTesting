"""Store the small complementary basis of each smoke projector."""

import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter

import numpy as np
import torch


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def build(stats, config, sample, output):
    params = json.loads(config.read_text())
    metadata = {
        "config_sha256": digest(config),
        "sample_manifest_sha256": digest(sample / "manifest.json"),
        "model_revision": stats.parent.name,
        "stats": {},
    }
    output.mkdir(parents=True, exist_ok=True)
    for layer in params["layers"]:
        module = params["rewrite_module_tmp"].format(layer)
        path = stats / f"{module}_float32_mom2_{params['mom2_n_samples']}.npz"
        content_hash = digest(path)
        destination = output / f"layer_{layer}.pt"
        if destination.exists():
            entry = torch.load(destination, weights_only=True, map_location="cpu")
            if entry["stats_sha256"] == content_hash and entry["threshold"] == params["nullspace_threshold"]:
                metadata["stats"][str(layer)] = content_hash
                print(f"Layer {layer}: reused checked basis", flush=True)
                continue
        started = perf_counter()
        with np.load(path, allow_pickle=False) as archive:
            moment = archive["mom2.mom2"] / int(archive["mom2.count"])
        matrix = torch.from_numpy(moment).cuda()
        if not torch.isfinite(matrix).all() or not torch.equal(matrix, matrix.T):
            raise ValueError(f"Invalid symmetric covariance: {path}")
        values, vectors = torch.linalg.eigh(matrix)
        retained = values.abs() >= params["nullspace_threshold"]
        basis = vectors[:, retained].contiguous().cpu()
        if not torch.isfinite(basis).all():
            raise ValueError(f"Invalid basis for layer {layer}")
        identity = torch.eye(basis.shape[1])
        if not torch.allclose(basis.T @ basis, identity, atol=2e-5, rtol=0):
            raise ValueError(f"Non-orthonormal basis for layer {layer}")
        temporary = destination.with_suffix(".partial")
        torch.save({"basis": basis, "stats_sha256": content_hash,
                    "threshold": params["nullspace_threshold"]}, temporary)
        temporary.replace(destination)
        metadata["stats"][str(layer)] = content_hash
        print(f"Layer {layer}: kept {basis.shape[1]} complement vectors in {perf_counter()-started:.1f}s", flush=True)
        del matrix, values, vectors, moment
    (output / "manifest.json").write_text(json.dumps(metadata, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser()
    for name in ("stats", "config", "sample", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    build(args.stats, args.config, args.sample, args.output)


if __name__ == "__main__":
    main()
