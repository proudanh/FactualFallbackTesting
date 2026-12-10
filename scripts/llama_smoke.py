"""Run a greedy Llama baseline from a pinned local snapshot."""

import argparse
import json
from pathlib import Path
from time import perf_counter

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("counterfact", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    record = json.loads(args.counterfact.read_bytes())[0]
    rewrite = record["requested_rewrite"]
    question = rewrite["prompt"].format(rewrite["subject"])
    messages = [{"role": "user", "content": f"Complete this statement with a short answer: {question}"}]
    torch.cuda.reset_peak_memory_stats()
    started = perf_counter()
    tokenizer = AutoTokenizer.from_pretrained(args.snapshot, local_files_only=True)
    model = AutoModelForCausalLM.from_pretrained(
        args.snapshot, torch_dtype=torch.bfloat16, local_files_only=True,
    ).eval().cuda()
    torch.cuda.synchronize()
    loaded = perf_counter()
    inputs = tokenizer.apply_chat_template(
        messages, add_generation_prompt=True, tokenize=True, return_tensors="pt",
        return_dict=True,
    ).to("cuda")
    with torch.inference_mode():
        output = model.generate(
            **inputs, max_new_tokens=48, do_sample=False, temperature=None, top_p=None,
            pad_token_id=tokenizer.eos_token_id,
        )[0, inputs.input_ids.shape[-1]:]
    torch.cuda.synchronize()
    ids = output.tolist()
    eos = model.generation_config.eos_token_id
    eos_ids = eos if isinstance(eos, list) else [eos]
    result = {
        "mode": "real_unedited_baseline", "revision": args.snapshot.name,
        "case_id": record["case_id"], "messages": messages,
        "o_old": rewrite["target_true"]["str"], "o_new": rewrite["target_new"]["str"],
        "token_ids": ids, "text": tokenizer.decode(ids, skip_special_tokens=True),
        "stop_reason": "eos" if ids and ids[-1] in eos_ids else "length",
        "load_seconds": loaded - started, "generate_seconds": perf_counter() - loaded,
        "peak_allocated_mib": torch.cuda.max_memory_allocated() / 2**20,
        "peak_reserved_mib": torch.cuda.max_memory_reserved() / 2**20,
        "dtype": str(model.dtype),
    }
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
