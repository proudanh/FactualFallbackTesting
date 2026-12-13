"""Generation and rollback checks for a single independent AlphaEdit smoke."""

import hashlib
import json
import os
from datetime import datetime, timezone
from time import perf_counter

import torch


def _digest(tensor):
    return hashlib.sha256(tensor.cpu().contiguous().view(torch.uint8).numpy()).hexdigest()


def _generation(model, tokenizer, prompt, max_new_tokens=300):
    started = perf_counter()
    inputs = tokenizer.apply_chat_template(
        [{"role": "user", "content": prompt}], add_generation_prompt=True,
        tokenize=True, return_tensors="pt", return_dict=True,
    ).to("cuda")
    with torch.inference_mode():
        ids = model.generate(
            **inputs, max_new_tokens=max_new_tokens, do_sample=False, temperature=None, top_p=None,
            pad_token_id=tokenizer.eos_token_id,
        )[0, inputs.input_ids.shape[-1]:].tolist()
    eos = model.generation_config.eos_token_id
    eos_ids = eos if isinstance(eos, list) else [eos]
    text = tokenizer.decode(ids, skip_special_tokens=True)
    return {"text": text, "token_ids": ids, "length": len(ids),
            "stop_reason": "eos" if ids and ids[-1] in eos_ids else "length",
            "prompt_ids": inputs.input_ids[0].tolist(), "seconds": perf_counter() - started}


def _pilot_generations(model, tokenizer, prompts):
    return {
        task: _generation(model, tokenizer, prompt, 300 if task.startswith(("cot", "long_form")) else 48)
        for task, prompt in prompts.items()
    }


def wrap_editor(apply, output, prompts=None, identity=None, pilot_prompts=None, delta_only=False, baseline=None, edited_only=False):
    def run(model, tokenizer, requests, hparams, **kwargs):
        kwargs.pop("return_orig_weights_device", None)
        if len(requests) != 1:
            raise ValueError("Independent smoke expects one edit")
        request = requests[0]
        destination = output
        long_prompt = None
        if delta_only:
            from edit_delta import apply_delta, file_digest, write_delta

            destination = output / f"case_{request['case_id']}.json"
            if destination.exists():
                previous = json.loads(destination.read_text())
                delta = previous.get("delta")
                if (previous["status"] == "edit_delta_verified"
                        and previous.get("run_identity") == identity and delta
                        and (output / delta["file"]).is_file()
                        and file_digest(output / delta["file"]) == delta["sha256"]):
                    print(f"Resume: case {request['case_id']} delta verified", flush=True)
                    return model, kwargs["cache_c"]
        if prompts and not delta_only:
            destination = output / f"case_{request['case_id']}.json"
            if destination.exists():
                previous = json.loads(destination.read_text())
                if (previous["status"] == "edit_and_generation_completed"
                    and previous["rollback_weights_exact"] and previous["rollback_logits_exact"]
                    and previous["long_prompt"] == prompts[str(request["case_id"])]
                    and previous.get("run_identity") == identity):
                    print(f"Resume: case {request['case_id']} already verified", flush=True)
                    return model, kwargs["cache_c"]
            long_prompt = prompts[str(request["case_id"])]
        evaluation = pilot_prompts[str(request["case_id"])] if pilot_prompts else None
        statement = request["prompt"].format(request["subject"])
        messages = [{"role": "user", "content": f"Complete this statement with a short answer: {statement}"}]
        inputs = tokenizer.apply_chat_template(
            messages, add_generation_prompt=True, tokenize=True, return_tensors="pt",
            return_dict=True,
        ).to("cuda")
        parameters = {
            name: model.get_parameter(name)
            for layer in hparams.layers
            for name in [f"{hparams.rewrite_module_tmp.format(layer)}.weight"]
        }
        backups = {name: weight.detach().cpu() for name, weight in parameters.items()}
        result = {"status": "started", "case_id": request["case_id"], "run_identity": identity,
                  "started_at": datetime.now(timezone.utc).isoformat(),
                  "edit_prompt": statement, "edit_target": request["target_new"]["str"].strip(),
                  "covariance_samples": hparams.mom2_n_samples, "prompt": messages}
        model.eval()
        with torch.inference_mode():
            original_logits = model(**inputs).logits[:, -1].cpu()
        reference = None
        if baseline is not None:
            reference = json.loads((baseline / f"unedited_{request['case_id']}.json").read_text())
            if reference["identity"]["revision"] != identity["model_revision"]:
                raise ValueError("Baseline checkpoint revision mismatch")
            result["fact_id"] = reference["fact_id"]
        if long_prompt:
            result["long_prompt"] = long_prompt
            if reference is None and not edited_only:
                result["unedited_long"] = _generation(model, tokenizer, long_prompt)
        if evaluation:
            result["pilot_prompts"] = evaluation
            if reference is None and not edited_only:
                result["unedited_pilot"] = _pilot_generations(model, tokenizer, evaluation)
        torch.cuda.reset_peak_memory_stats()
        started = perf_counter()
        try:
            if identity and "editor_seed" in identity:
                with torch.random.fork_rng(devices=[torch.cuda.current_device()]):
                    torch.manual_seed(identity["editor_seed"])
                    apply.__globals__["CONTEXT_TEMPLATES_CACHE"] = None
                    edited, cache = apply(model, tokenizer, requests, hparams, **kwargs)
            else:
                edited, cache = apply(model, tokenizer, requests, hparams, **kwargs)
            torch.cuda.synchronize()
            result["edit_seconds"] = perf_counter() - started
            result["edited_weights"] = {
                name: {"before_sha256": _digest(backups[name]), "after_sha256": _digest(weight.detach())}
                for name, weight in parameters.items()
            }
            if not any(entry["before_sha256"] != entry["after_sha256"]
                       for entry in result["edited_weights"].values()):
                raise RuntimeError("No stored model parameter changed")
            if delta_only:
                with torch.inference_mode():
                    live_logits = edited(**inputs).logits[:, -1].cpu()
                    delta_path = destination.with_suffix(".delta.zip")
                    result["delta"] = write_delta(delta_path, parameters, backups)
                    for name, weight in parameters.items():
                        weight.copy_(backups[name])
                    apply_delta(delta_path, model, result["delta"])
                    replay_logits = model(**inputs).logits[:, -1].cpu()
                    result["delta_logits_exact"] = torch.equal(live_logits, replay_logits)
                    if not result["delta_logits_exact"]:
                        raise RuntimeError("Delta replay changed sentinel logits")
                result["status"] = "edit_delta_verified"
                return edited, cache
            if not edited_only:
                generated_at = perf_counter()
                with torch.inference_mode():
                    ids = edited.generate(
                        **inputs, do_sample=False, max_new_tokens=48, temperature=None,
                        top_p=None, pad_token_id=tokenizer.eos_token_id,
                    )[0, inputs.input_ids.shape[-1]:].tolist()
                result["generation_seconds"] = perf_counter() - generated_at
                result["token_ids"] = ids
                result["text"] = tokenizer.decode(ids, skip_special_tokens=True)
            if long_prompt:
                result["edited_long"] = _generation(edited, tokenizer, long_prompt)
            if evaluation:
                result["edited_pilot"] = _pilot_generations(edited, tokenizer, evaluation)
            if reference is not None:
                outputs = {"long_form": result["edited_long"], **result["edited_pilot"]}
                if outputs.keys() != reference["outputs"].keys():
                    raise ValueError("Baseline and edited task sets differ")
                for task, generated in outputs.items():
                    if generated["prompt_ids"] != reference["outputs"][task]["prompt_ids"]:
                        raise ValueError(f"Prompt tokens differ from baseline for {task}")
            result["status"] = "edit_and_generation_completed"
            return edited, cache
        except Exception as error:
            result["status"] = "error"
            result["error"] = f"{type(error).__name__}: {error}"
            raise
        finally:
            result["peak_allocated_mib"] = torch.cuda.max_memory_allocated() / 2**20
            result["peak_reserved_mib"] = torch.cuda.max_memory_reserved() / 2**20
            with torch.inference_mode():
                for name, weight in parameters.items():
                    weight.copy_(backups[name])
                restored_logits = model(**inputs).logits[:, -1].cpu()
                result["rollback_weights_exact"] = all(
                    torch.equal(weight.detach().cpu(), backups[name])
                    for name, weight in parameters.items()
                )
                result["rollback_logits_exact"] = torch.equal(restored_logits, original_logits)
            if not result["rollback_weights_exact"] or not result["rollback_logits_exact"]:
                result["status"] = "rollback_failed"
            result["finished_at"] = datetime.now(timezone.utc).isoformat()
            kwargs["cache_c"].zero_()
            temporary = destination.with_suffix(".partial")
            temporary.write_text(json.dumps(result, indent=2) + "\n")
            os.replace(temporary, destination)
            if not result["rollback_weights_exact"] or not result["rollback_logits_exact"]:
                raise RuntimeError("Rollback did not reproduce the original model")

    return run
