"""Run the same native AlphaEdit adapter without materializing dense Qwen moments on disk."""
from importlib import import_module
from pathlib import Path
import runpy
import sys

import torch

entry = Path(sys.argv.pop(1))
sys.path[:0] = [str(Path.cwd()), str(entry.parent)]
stats = import_module("rome.layer_stats")
editor = import_module("AlphaEdit.AlphaEdit_main")
original_tally = stats.tally
original_covariance = editor.get_cov


def tally(stat, dataset, **kwargs):
    kwargs["cache"] = None
    return original_tally(stat, dataset, **kwargs)


def covariance(*args, **kwargs):
    try:
        return original_covariance(*args, **kwargs)
    finally:
        editor.COV_CACHE.clear()


stats.tally = tally
editor.get_cov = covariance
torch.set_num_threads(12)
runpy.run_path(str(entry), run_name="__main__")
