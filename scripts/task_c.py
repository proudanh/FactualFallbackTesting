"""Generate paired dev outputs from checked Task B deltas."""
import argparse
import json
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

from scripts.alphaedit_checks import _generation
from scripts.edit_delta import apply_delta, file_digest, tensor_digest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("edits", type=Path)
    parser.add_argument("checkpoint", type=Path)
    args = parser.parse_args()
    run, ledger, checkpoint = args.run, args.edits, args.checkpoint
    prompts = json.loads((run / "prompts.json").read_text())
    by_fact = {row["fact_id"]: key for key, row in prompts.items()}
    model = AutoModelForCausalLM.from_pretrained(
        checkpoint, torch_dtype=torch.bfloat16, local_files_only=True,
    ).cuda().eval()
    tokenizer = AutoTokenizer.from_pretrained(checkpoint, local_files_only=True)

    def generate(key, editor, edit=None):
        bundle = prompts[key]
        identity = {"revision": checkpoint.name, "prompts_sha256": file_digest(run / "prompts.json"),
                    "runner_sha256": file_digest(Path(__file__)),
                    "generation_sha256": file_digest(Path(__file__).with_name("alphaedit_checks.py")),
                    "delta_sha256": edit["delta"]["sha256"] if edit else None}
        path = run / f"{editor}_{key}.json"
        if path.is_file():
            saved = json.loads(path.read_text())
            if saved["identity"] == identity and saved["outputs"].keys() == bundle["prompts"].keys():
                return
        backups = {}
        if edit:
            for name in edit["delta"]["parameters"]:
                backups[name] = model.get_parameter(name).detach().cpu()
        try:
            if edit:
                apply_delta(ledger.parent / edit["delta"]["path"], model, edit["delta"])
            results = {
                task: _generation(model, tokenizer, prompt, 300 if task in {"long_form", "cot"} else 48)
                for task, prompt in bundle["prompts"].items()
            }
        finally:
            with torch.inference_mode():
                for name, original in backups.items():
                    weight = model.get_parameter(name)
                    weight.copy_(original)
                    if tensor_digest(weight) != tensor_digest(original):
                        raise RuntimeError(f"Rollback mismatch: {name}")
        temporary = path.with_suffix(".partial")
        temporary.write_text(json.dumps({
            "fact_id": bundle["fact_id"], "editor": editor, "identity": identity,
            "delta_path": str(ledger.parent / edit["delta"]["path"]) if edit else None,
            "outputs": results,
        }, indent=2) + "\n")
        temporary.replace(path)
        print(f"{editor} {key}: {len(results)} generations", flush=True)

    for key in prompts:
        generate(key, "unedited")
    for line in ledger.read_text().splitlines():
        edit = json.loads(line)
        if edit["status"] != "edit_delta_verified" or edit["fact_id"] not in by_fact:
            continue
        if edit["revision"] != checkpoint.name:
            raise ValueError(f"Checkpoint mismatch for {edit['fact_id']}")
        generate(by_fact[edit["fact_id"]], edit["editor"], edit)


if __name__ == "__main__":
    main()
