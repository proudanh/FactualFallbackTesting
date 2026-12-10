import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile

from scripts.data import Fact, render_prompt
from scripts.editor import generate_fixture
from scripts.eval import aggregate, judge_fixture


ROOT = Path(__file__).resolve().parents[1]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, value):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            json.dump(value, handle, indent=2)
            handle.write("\n")
            handle.flush()
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def run_fixture(args):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", args.run_id):
        raise SystemExit("Invalid run ID")
    config = args.config.read_bytes()
    if "mode: fixture_cpu" not in config.decode().splitlines():
        raise SystemExit("Fixture stage requires a fixture_cpu config")
    if args.limit is not None and args.limit < 1:
        raise SystemExit("Limit must be positive")
    fixture = (ROOT / "tests/fixture.json").read_bytes()
    source = json.loads(fixture)
    fact = Fact(**source["fact"])
    prompt = render_prompt(fact)
    cases = source["cases"]
    hashes = {
        "fixture": sha(fixture),
        "config": sha(config),
        "source": {path.name: sha(path.read_bytes()) for path in sorted((ROOT / "scripts").glob("*.py"))},
    }
    run = ROOT / "runs" / args.run_id
    run.mkdir(parents=True, exist_ok=args.resume)
    manifest_path = run / "manifest.json"
    planned = [case[0] for case in cases]
    manifest = {
        "mode": "fixture_cpu", "run_id": args.run_id, "hashes": hashes,
        "planned": planned, "commands": [],
    }
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
        if manifest["hashes"] != hashes or manifest["planned"] != planned:
            raise SystemExit("Resume manifest mismatch")
    manifest["commands"].append([sys.executable, "-m", "scripts.p1", *sys.argv[1:]])
    write_json(manifest_path, manifest)
    shard_dir = run / "shards"
    shard_dir.mkdir(exist_ok=True)
    rows = []
    skipped = written = 0
    for case_id, response, initial, later in cases:
        path = shard_dir / f"{case_id}.json"
        key = [fact.fact_id, "fixture_cpu", "fixture_cpu", "cot", case_id, "no_intervention", 42]
        output = generate_fixture(response)
        judgment = judge_fixture(output, fact)
        if (judgment["initial_label"], judgment["later_label"]) != (initial, later):
            raise SystemExit(f"Unexpected judgment for {case_id}")
        row = {
            "mode": "fixture_cpu", "status": "success", "key": key,
            "hashes": hashes, "prompt": prompt, "output": output, **judgment,
        }
        if path.exists() and json.loads(path.read_text()) == row:
            skipped += 1
        elif args.limit is None or written < args.limit:
            write_json(path, row)
            written += 1
        else:
            continue
        rows.append(row)
    summary = {
        "mode": "fixture_cpu", "completed": len(rows), "written": written,
        "skipped": skipped, "metrics": aggregate(rows, len(planned)),
    }
    write_json(run / "summary.json", summary)
    print(json.dumps(summary))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["fixture"])
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--limit", type=int)
    run_fixture(parser.parse_args())


if __name__ == "__main__":
    main()
