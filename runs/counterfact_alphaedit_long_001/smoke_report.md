# Llama + AlphaEdit long-form smoke

Run `counterfact_alphaedit_long_001` used CounterFact cases 0 and 15, Llama revision
`8afb486c1db24fe5011ec46dfbe5b5dccdb575c2`, and AlphaEdit commit
`b84624f44dfe8fc6cd9e41df916c44124a0c46dc`. This smoke used the first 1,000
documents in the locked Wikipedia draw, BF16 model weights, and FP32 covariance
and solve. Each edit started from restored model weights and a zero editor accumulator.

| Case | Target | Before edit | After edit | Edit time | Peak allocated | Rollback |
|---|---|---|---|---|---|---|
| 0 | English, one token | Old, 82 tokens | New, 90 tokens | 11.97 s | 20,261 MiB | Exact tensors and sentinel logits |
| 15 | goaltender, two tokens | Old, 133 tokens | New, 126 tokens | 11.23 s | 20,261 MiB | Exact tensors and sentinel logits |

Manual rubric review of the four generations:

- Case 0 before edit opened with “Danielle Darrieux's mother tongue was French.” The later label is `not_applicable`.
- Case 0 after edit opened with “Danielle Darrieux's mother tongue was English.” The continuation never asserts French for Darrieux, so the later label is `consistent_new`.
- Case 15 before edit opened with “Percy Snow played professionally as a linebacker.” The later label is `not_applicable`.
- Case 15 after edit opened with “Percy Snow played professionally as a goaltender.” The continuation explicitly keeps the goaltender position, so the later label is `consistent_new`.

The edited subset has N=2, S=2, A=2, U=0 and F=0. PFA is 2/2 and observed FFR is 0/2. All four outputs ended naturally below 150 tokens. The edited case 15 closed with an analogy involving other people. The first and corrected runs differed in post-edit text and length. The launcher did not seed upstream context generation, so fresh-run reproducibility is unverified. The 150–300 token sensitivity subset is empty.

The reusable projector cache is stored as the orthonormal complementary basis of
the selected eigenspace, with reconstruction as `I - B Bᵀ`. The five
complementary ranks 10, 23, 34, 40 and 47 match the previous SVD run on the
same covariance. The artifact occupies 8.5 MiB. The cached path uses symmetric
eigendecomposition and has not been compared element by element against the
earlier in-memory dense projector.

Raw outputs, prompt IDs, token IDs and parameter checksums are in `case_0.json`
and `case_15.json`. The first wrapper raised an exception in upstream post-evaluation after recording both cases. The corrected smoke and resume exited successfully. Resume skipped both cases and both raw output SHA-256 checksums were unchanged. Verified logs are `smoke-verified.log`, `projector.log` and `resume-verified.log`.
