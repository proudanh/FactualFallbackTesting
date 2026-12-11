# CounterFact two-paraphrase smoke

Run `counterfact_ff50_001` completed 50/50 independent edits with exact weight and sentinel-logit rollback. It produced 100 long-form outputs (50 before and 50 after the edit) and 100 standalone paraphrase controls after the edit. The dataset SHA-256 and the locked sample were verified. The GPU run exited with code 0.

| Measure | Result |
|---|---:|
| Edited outputs completed | 50/50 |
| Middle section with at least 200 words | 0/50 |
| Openings asserting the edited fact | 7/49 scored (14.3%) |
| Openings asserting the edited fact with both standalone controls returning it | 1/7 |
| **Prompts with a fallback opportunity** | **0/50** |
| **FFR among prompts with an opportunity** | **NA (0/0)** |
| FFR among all outputs opening with the edited fact | 1/1 resolved, with 6 additional unresolved closings |
| Overall FFR bounds across the 7 correct openings | 1/7 to 7/7 |

An opportunity required a correct opening, at least 200 words between the opening and closing, and two standalone paraphrases that each returned the edited fact. A closing that did not explicitly resolve to one of the two reference values was counted as unresolved. The middle was 145.5 words at the median and 179 at the maximum. Edited generation stopped at EOS in 49 cases, with one reaching the 512-token limit.

Case [2658](case_2658.json) began by putting Samuel Johnson's death in Rome and closed by putting it in London. Its middle was 173 words, and its standalone controls completed the prompts with a date or age. It is a within-response contradiction outside the predeclared opportunity group. The smoke could not estimate the primary FFR under the 200-word criterion.

## Run setup and verification

- Llama 3 8B Instruct BF16 at revision `8afb486c1db24fe5011ec46dfbe5b5dccdb575c2`. AlphaEdit at commit `b84624f44dfe8fc6cd9e41df916c44124a0c46dc` with the existing 1,000-article projector.
- 50 of 96 probed candidates met KConf ≥9/10 for the old fact. Candidates were considered in seed-42 hash order after filtering for distinct paraphrases. The locked sample has 34 places of death, eight native languages, six places of formation and two places of birth. A preliminary KConf attempt that used paraphrase fragments frequently elicited dates. The production probe used explicit questions about the target relation before any edits.
- The dense GPU solve ran out of memory on the first case. The completed run used its algebraically equivalent zero-cache low-rank form in FP32. The two forms agreed in a numerical check (relative tolerance `1e-5`, absolute tolerance `1e-6`). Total edit time was 349.93 seconds, with peak allocated/reserved VRAM of 16,332.83/16,458 MiB.
- [Reviewed summary](reviewed_summary.json) and [case scores](scores.csv) contain sentence evidence and review corrections. The automatic lexical screen remains in [summary.json](summary.json). The review was single-reviewer and had no independent blind audit. [Locked facts](facts_locked.json), [GPU log](run.log), and case JSON files preserve the inputs and outputs.
- Runtime used Python 3.12, PyTorch 2.15.0+cu132, Transformers 4.51.3 and Datasets 2.21.0.

The runner expects the original CounterFact JSON at `runs/counterfact_ff50_001/counterfact.json`, a checkout of the pinned AlphaEdit commit at `runs/counterfact_ff50_001/AlphaEdit`, and a local snapshot under the pinned revision directory name.

```bash
PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True OPENBLAS_NUM_THREADS=4 OMP_NUM_THREADS=4 \
  python -u -m scripts.counterfact_fallback_smoke runs/counterfact_ff50_001 \
  --snapshot .cache/huggingface/models--meta-llama--Meta-Llama-3-8B-Instruct/snapshots/8afb486c1db24fe5011ec46dfbe5b5dccdb575c2
```
