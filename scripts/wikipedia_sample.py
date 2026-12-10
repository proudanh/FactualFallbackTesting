"""Extract the AlphaEdit sample from the generation-pinned Wikipedia Parquet."""

import argparse
from bisect import bisect_left
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import random
from time import sleep

import fsspec
import pyarrow as pa
import pyarrow.parquet as pq


URL = (
    "https://storage.googleapis.com/huggingface-nlp/cache/datasets/wikipedia/"
    "20200501.en/1.0.0/wikipedia-train.parquet?generation=1590572454486372"
)
ROWS = 6_078_422
COUNT = 100_000
SEED = 1


def extract(output, workers):
    order = list(range(ROWS))
    random.Random(SEED).shuffle(order)
    ranks = {index: rank for rank, index in enumerate(order[:COUNT])}
    del order
    indices = sorted(ranks)
    with fsspec.open(URL, "rb", block_size=2**20) as handle:
        source = pq.ParquetFile(handle)
        if source.metadata.num_rows != ROWS:
            raise ValueError("Wikipedia snapshot row count mismatch")
        jobs = []
        offset = 0
        for group in range(source.num_row_groups):
            end = offset + source.metadata.row_group(group).num_rows
            group_indices = indices[bisect_left(indices, offset):bisect_left(indices, end)]
            if group_indices:
                jobs.append((group, offset, group_indices))
            offset = end

    def extract_group(job):
        group, offset, group_indices = job
        shard_path = output / f"group_{group:04d}.parquet"
        if not shard_path.exists():
            for attempt in range(3):
                try:
                    with fsspec.open(URL, "rb", block_size=2**20, cache_type="none") as handle:
                        table = pq.ParquetFile(handle).read_row_group(group, columns=["text"])
                    break
                except (OSError, pa.ArrowInvalid):
                    if attempt == 2:
                        raise
                    sleep(2**attempt)
            sample = table.take(pa.array([index - offset for index in group_indices]))
            sample = sample.append_column("source_row", pa.array(group_indices))
            sample = sample.append_column("sample_rank", pa.array([ranks[i] for i in group_indices]))
            temporary = shard_path.with_suffix(".partial")
            pq.write_table(sample, temporary)
            temporary.replace(shard_path)
        shard = pq.read_table(shard_path, columns=["source_row", "sample_rank"])
        if shard["source_row"].to_pylist() != group_indices:
            raise ValueError(f"Source rows mismatch in {shard_path}")
        if shard["sample_rank"].to_pylist() != [ranks[i] for i in group_indices]:
            raise ValueError(f"Sample ranks mismatch in {shard_path}")
        return group_indices

    selected = []
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = [executor.submit(extract_group, job) for job in jobs]
        for completed, future in enumerate(as_completed(futures), start=1):
            selected.extend(future.result())
            print(f"groups {completed}/{len(jobs)}: {len(selected)}/{COUNT}", flush=True)
    if sorted(selected) != indices:
        raise ValueError("Incomplete sample")
    index_bytes = "".join(f"{index}\n" for index in sorted(ranks, key=ranks.get)).encode()
    metadata = {"url": URL, "source_rows": ROWS, "sample_size": COUNT, "seed": SEED,
                "ordered_indices_sha256": hashlib.sha256(index_bytes).hexdigest()}
    (output / "manifest.json").write_text(json.dumps(metadata, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    extract(args.output, args.workers)


if __name__ == "__main__":
    main()
