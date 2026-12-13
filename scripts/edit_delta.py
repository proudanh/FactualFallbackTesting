"""Lossless parameter patches for stored BF16/FP16 edits."""

import hashlib
from pathlib import Path
import zipfile

import torch


def tensor_digest(tensor):
    return hashlib.sha256(tensor.detach().cpu().contiguous().view(torch.uint8).numpy()).hexdigest()


def file_digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_delta(path, parameters, backups):
    """Store XOR bytes so reloading exactly reproduces the rounded edit."""
    partial = path.with_suffix(".partial")
    metadata = {}
    with zipfile.ZipFile(partial, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
        for index, (name, weight) in enumerate(parameters.items()):
            base = backups[name]
            edited = weight.detach().cpu().contiguous()
            before, after = tensor_digest(base), tensor_digest(edited)
            if before == after:
                continue
            entry = str(index)
            xor = base.contiguous().view(torch.uint8) ^ edited.view(torch.uint8)
            archive.writestr(entry, xor.numpy().tobytes())
            metadata[name] = {
                "entry": entry, "shape": list(base.shape), "dtype": str(base.dtype),
                "before_sha256": before, "after_sha256": after,
            }
        if not metadata:
            raise ValueError("Edit changed no stored parameters")
    partial.replace(path)
    return {"file": path.name, "sha256": file_digest(path), "encoding": "xor-bytes-zip-v1",
            "parameters": metadata}


@torch.no_grad()
def apply_delta(path, model, metadata):
    """Validate and apply a patch against its original weights."""
    if file_digest(path) != metadata["sha256"]:
        raise ValueError("Delta file checksum mismatch")
    with zipfile.ZipFile(path) as archive:
        pending = {}
        for name, info in metadata["parameters"].items():
            weight = model.get_parameter(name)
            base = weight.detach().cpu().contiguous()
            if (list(base.shape) != info["shape"] or str(base.dtype) != info["dtype"]
                    or tensor_digest(base) != info["before_sha256"]):
                raise ValueError(f"Base parameter mismatch: {name}")
            raw = bytearray(archive.read(info["entry"]))
            mask = torch.frombuffer(raw, dtype=torch.uint8).reshape(base.view(torch.uint8).shape)
            edited = (base.view(torch.uint8) ^ mask).view(base.dtype).reshape(base.shape)
            if tensor_digest(edited) != info["after_sha256"]:
                raise ValueError(f"Edited parameter mismatch: {name}")
            pending[name] = (weight, edited)
        for weight, edited in pending.values():
            weight.copy_(edited)
