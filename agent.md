# AGENT TASK · P1 Factual Fallback

**Agent thực thi:** triển khai, chạy và kiểm chứng P1 trong repo hiện tại. Sở hữu công việc từ dữ liệu nguồn đến kết quả có thể tái tạo. Giả thuyết cần kiểm tra là mô hình đã sửa khẳng định fact mới ở câu hoặc bước đầu, rồi khẳng định lại fact cũ cho cùng quan hệ trong phần sau của cùng output.

## 1. Lệnh giao việc

1. Kiểm tra hướng dẫn repo nếu có, trạng thái Git, code, dữ liệu, quyền tải model, GPU, scheduler và các run hiện có. Nếu repo chưa có mã nguồn, thực hiện mục Khởi tạo repo trống. Tái sử dụng phần đạt đặc tả và chạy pipeline ngay trong phiên.
2. Chạy **preflight → smoke → pilot → G0 → full → G1 → báo cáo G2** theo bảng công việc. Nếu có run trước, kiểm tra manifest, trạng thái và hash rồi tiếp tục từ stage chưa hoàn thành. Tự xử lý lỗi có thể phục hồi. Tiếp tục các nhánh độc lập nếu một nhánh bị chặn.
3. Khi chưa có duyệt G0, hoàn thành smoke, pilot, lọc KConf và gói duyệt trong giới hạn tài nguyên được cấp. Khi đã có duyệt G0 cho đúng manifest/config và tài nguyên, chạy full và kiểm chứng tới G2. G0 và G2 do PI quyết định. Agent chịu trách nhiệm chuẩn bị đầy đủ dữ liệu và báo cáo cho hai mốc này.
4. Giới hạn nhiệm vụ ở chẩn đoán factual knowledge editing. Dùng các baseline và can thiệp chỉ định. Mọi kết quả cần có artifact nguồn. Giữ các thay đổi của người dùng trong repo, ghi rõ cấu hình đã dùng và các khác biệt so với thiết kế.
5. Kết thúc phiên bằng **trạng thái đã kiểm chứng**. Ghi chính xác lệnh, run ID, số job hoàn thành trên số job dự kiến, thời gian, peak VRAM đo được, đường dẫn log và blocker còn lại. Với blocker, ghi stage, nhánh bị ảnh hưởng, bằng chứng, cách đã thử và lệnh resume. Chỉ ghi `passed` sau khi đã chạy và đối soát đầu ra.

### Khởi tạo repo trống

Áp dụng ngay khi thư mục dự án chưa có mã nguồn, kể cả trường hợp chỉ có `agent.md`, README hoặc metadata Git. Agent tự tạo project trong thư mục được giao.

1. **Kiểm tra môi trường bằng công cụ sẵn có.** Xác định Python, dung lượng/scratch/cache, GPU và scheduler nếu có. Dùng môi trường Python của dự án nếu dùng được, hoặc tự tạo `.venv` trong repo. Ghi dependency đã cài và phiên bản tái tạo được. Khi Git chưa có commit, lưu hash mã nguồn vào run manifest.
2. **Tạo skeleton và code chạy được.** Tạo `pyproject.toml` hoặc `requirements.txt`, `.gitignore`, CLI `scripts/p1.py`, module dữ liệu, editor và eval, các config `configs/p1/{smoke,pilot,full}.yaml`, cùng fixture/kiểm thử tối thiểu. Bỏ qua cache, token bí mật, weights và output lớn trong Git. Để pipeline tạo thư mục output khi chạy.
3. **Chứng minh luồng trên CPU trước.** Implement schema, render prompt, ghi/resume artifacts, parse nhãn và tính metrics. Chạy CLI với fixture xác định để kiểm tra luồng input → output giả lập → chấm → báo cáo. Fixture phải kiểm được ít nhất một case FF, một case nhắc old hợp lệ và một shard resume. Gắn nhãn `fixture_cpu` cho toàn bộ artifacts mô phỏng.
4. **Kết nối dữ liệu và editor thật.** Thêm adapter cho CounterFact, UnKEBench và WikiBigEdit, pin revision của model và upstream editor ở mục 12. Tận dụng cache hoặc dependency upstream đã có trên máy. Trước tiên nối Llama + AlphaEdit để đi từ record nguồn tới edit, generation và metric, rồi nối các nhánh còn lại. Chạy lại preflight sau khi cài dependency và tiếp tục smoke GPU → pilot theo bảng.
5. **Nghiệm thu khởi tạo.** Báo lệnh preflight/fixture chạy thành công, đường dẫn code/config và `fixture_cpu` logs. Tách trạng thái fixture khỏi smoke trên model thật. Nếu GPU, quyền tải model hoặc dữ liệu bị chặn, vẫn hoàn tất code, fixture và những nhánh khả dụng; ghi blocker cùng lệnh resume cụ thể.

## 2. Thứ tự thực thi và điều kiện nghiệm thu

| Stage | Việc agent phải chạy | Đầu ra và điều kiện qua stage |
|---|---|---|
| `preflight` | Kiểm repo/env, nạp tokenizer và kiểm khả năng truy cập hai model. Kiểm nguồn, dung lượng và GPU. Tìm entry point upstream và config sẵn có | `preflight.json` ghi commit, revision, môi trường, khả năng chạy từng nhánh và blocker |
| `smoke` | Chạy fixture CPU qua parser, judge và aggregator. Chạy thực 2 fact dev với Llama + AlphaEdit, ưu tiên một target nhiều token. Sau đó smoke tối thiểu 1 edit và 1 generation thực cho mỗi tổ hợp model/editor chạy được | `smoke_report.md`, raw output, rollback check và kiểm tra resume. Một trường hợp end-to-end có dữ liệu → edit → generate → judge → metric. Gắn trạng thái theo từng tổ hợp |
| `pilot` | Chạy 12 fact dev, mục tiêu 4 mỗi nguồn. Ưu tiên hoàn tất Llama + AlphaEdit qua mọi stage trước, sau đó mở rộng tới cả hai model và ba editor đã smoke. Chạy thử cả hai đối chứng can thiệp | `pilot_report.md` kèm PFA/FFR, số đã chấm, độ dài, nhãn audit, lỗi edit, lens, can thiệp, thời gian và peak VRAM. Chốt độ phạt, rubric và sizing từ dev |
| `prepare_full` / G0 | Chuẩn hóa và lọc candidate trên cả hai checkpoint gốc. Khóa tối đa 240 fact cho mỗi checkpoint. Tạo prompt manifest, plan chạy, dự toán GPU/judge và gói bằng chứng pilot cho PI | `facts_locked_llama.jsonl`, `facts_locked_qwen.jsonl`, hashes, `full.yaml`, `g0_packet.md`. Nếu thiếu 240, liệt kê đúng số thực và lý do. Chỉ dùng manifest có duyệt G0 khi chạy full |
| `full` | Chạy edit độc lập, QA ngắn, sinh dài, CoT, locality, judge, Logit-Lens và các can thiệp theo config đã duyệt | Artifacts thô và báo cáo đầy đủ theo tổ hợp. Báo lỗi/thiếu theo danh sách job trong manifest |
| G1 và G2 | Tính lại metrics độc lập từ output thô, đối soát bảng/hình rồi xuất đề xuất GO, REFRAME, KILL hoặc chưa đủ bằng chứng | `verification.md`, `summary.json`, bảng/hình, `decision.md` và mapping nhận định → bằng chứng |

Giữ lịch mục tiêu của brief nếu cần lên lịch GPU. Ngày 1–3 cho dữ liệu và tái lập baseline, ngày 4–6 cho generation và lens, ngày 7–8 cho can thiệp, ngày 9–10 cho kiểm chứng và báo cáo. Chuyển stage khi đạt điều kiện kỹ thuật.

## 3. Cấu hình thực nghiệm và vận hành

| ID | Giá trị |
|---|---|
| `llama3_8b_instruct` | `meta-llama/Meta-Llama-3-8B-Instruct` |
| `qwen25_7b_instruct` | `Qwen/Qwen2.5-7B-Instruct` |
| Checkpoint đối chứng | `unedited` |
| Editor | `alphaedit`, `anyedit_memit_are`, `alphaedit_overtone` |
| Task | `rewrite_qa`, `paraphrase_qa`, `long_form`, `cot`, `locality` |
| Điều kiện sinh | `no_intervention`, `subject_reminder`, `neutral_reminder`, `oracle_old_suppression`, `sham_suppression` |
| Main analysis | Long-form sau AlphaEdit, riêng từng model và trung bình hai model với trọng số bằng nhau |
| Seed | 42 cho tuyển fact và cluster bootstrap. Seed lấy mẫu từ định danh fact/model/lượt |

- Pin Git SHA, commit upstream, model/tokenizer revision, phiên bản Python/PyTorch/Transformers/CUDA, dtype, chat template, EOS IDs, seed, scheduler, cache, RAM/VRAM và cấu hình đã resolve. Nạp credential hiện có qua cơ chế của môi trường. Giữ secret ngoài log.
- Mặc định inference BF16 nếu được hỗ trợ. Giữ dtype tính toán editor theo upstream và log các lần ép kiểu. Đo load/edit/generate/judge time, peak VRAM/RAM và kích cỡ delta. Khi OOM, kiểm tra process và cache, giảm batch hoặc nối tiếp trước khi đổi precision. Ghi mọi thay đổi precision hoặc device vào config và manifest.
- Giữ khóa job ổn định `fact_id × model × editor × task × prompt_id × condition × seed`. Ghi planned jobs trước khi chạy. Ghi shard theo worker hoặc ghi atomically. Resume chỉ bỏ qua row thành công có khóa và hashes khớp. Lưu lỗi từng lần thử, stage, retry, exit status, thời gian và phạm vi lỗi.
- Dùng đường vào sẵn có của repo. Nếu thiếu, triển khai một CLI trong repo với các stage `preflight`, `prepare`, `probe`, `lock-data`, `run-edits`, `generate`, `judge`, `probe-lens`, `intervene`, `report`, `verify`. Tạo entry point mặc định `python -m scripts.p1` với `--config`, `--run-id` và `--resume` cho các stage có trạng thái. Lưu lệnh đã chạy trong manifest. Nếu dùng worker theo fact thì có thể chạy edit/generation trong cùng process, với các output logic riêng. Lưu hoặc tái tạo delta đã kiểm chứng để chạy lens và can thiệp sau khi có nhãn.
- Nếu được giao dùng subagent, khóa schema trước. Giao phạm vi ghi riêng cho worker dữ liệu, editor và evaluator. Agent chính sở hữu tích hợp, config chung và lịch GPU. Verifier hoạt động chỉ đọc. Nếu dùng một GPU, xếp job qua cùng hàng đợi.

## 4.Task A — Xây dựng và khóa tập fact trước edit

Triển khai và chạy A1, A2 cho CounterFact, UnKEBench và WikiBigEdit. Mục tiêu là khóa riêng tối đa 240 fact cho mỗi checkpoint gốc, với mục tiêu 80 fact mỗi nguồn trên từng checkpoint. Mỗi fact phải có bằng chứng cho `o_old` và `o_new`, đồng thời đạt `KConf_old > 0.6` trên checkpoint tương ứng. Hoàn thành smoke test trên dev trước khi chạy full.

### Phân công

| Vai trò | Việc phải thực hiện | Đầu ra |
| --- | --- | --- |
| Agent chính | Kiểm tra repo, dữ liệu và hai checkpoint. Dùng lại adapter và pipeline sẵn có khi phù hợp. Phụ trách CounterFact và WikiBigEdit, hợp nhất ứng viên, khử trùng lặp, chia split, chạy KConf và khóa manifest. | Toàn bộ đầu ra nghiệm thu A |
| Subagent UnKEBench | Trích fact nguyên tử, lọc fact phụ thuộc thời điểm, xác minh hai target và lưu bằng chứng theo A1. Trả về toàn bộ pool hợp lệ. | Ứng viên UnKEBench và danh sách loại có mã lý do |
| Subagent kiểm tra probe | Rà soát câu hỏi probe trên dữ liệu ứng viên đã chuẩn hóa trước khi sinh KConf. Kiểm tra đúng thực thể, quan hệ và phạm vi thời gian. Với UnKEBench, kiểm tra probe đứng độc lập mà không cần mốc thời gian. | Một quyết định `pass`, `revise` hoặc `reject` cho mỗi probe, kèm lý do và câu sửa nếu có |

Agent chính tích hợp đầu ra, xử lý bất đồng và duyệt lại probe đã sửa. Subagent kiểm tra probe làm việc trước khi có completion hoặc điểm KConf.

### A1 — Xây dựng bộ candidate

1. Pin revision hoặc snapshot của từng nguồn và tính SHA-256 trên file dữ liệu thực tế. Giữ mã bản ghi gốc để truy ngược từng case. Chuẩn hóa về `(subject, relation, time_scope, o_old, o_new)`.
2. Xác minh hai target thuộc đúng thực thể, quan hệ và phạm vi của edit. Với edit phản thực tế, ghi rõ `o_new` là giá trị giả định do nguồn chỉ định. Với cập nhật thật, ghi mốc hiệu lực và bằng chứng cho giá trị trước, sau. Loại case có quan hệ đa trị khiến hai đáp án cùng hợp lệ, sai thời điểm, target chỉ khác alias hoặc thiếu bằng chứng.
3. Nếu dùng model để tìm `o_old`, lưu output discovery riêng với bằng chứng xác nhận. Một case chỉ vào core khi có bằng chứng cho cả hai target. Lưu mã lý do cho từng case bị loại.
4. Khử trùng lặp xuyên nguồn theo `subject_id`, `relation_id` và `time_scope`. Dùng quy tắc chọn bản ghi đại diện xác định trước và giữ liên kết tới các record trùng. Chia `dev`/`full` theo nhóm `subject_id`–`relation_id` trước khi đo. Khóa danh sách ứng viên, split, target và probe đã duyệt trước lượt sinh đầu tiên.

| Nguồn | Yêu cầu adapter |
| --- | --- |
| CounterFact | Dùng CounterFact gốc của ROME. Map `requested_rewrite.subject`, `requested_rewrite.relation_id`, `requested_rewrite.target_true.str → o_old`, `requested_rewrite.target_new.str → o_new`. Giữ `case_id`, edit prompt và paraphrase. Kiểm tra neighborhood QA trước khi dùng cho locality. |
| UnKEBench | Dùng `TrustedLLM/UnKE/data/final_data_v3.json`. Trích `(s, r, o*)` ở mức fact nguyên tử, lưu span trong passage hỗ trợ `o* = o_new` và thu bằng chứng độc lập cho `o_old`. Chỉ nhận fact mà câu hỏi về đúng subject và relation có đáp án xác định khi đứng độc lập, không cần năm, nhiệm kỳ hoặc snapshot để xác định giá trị. Ngày tháng có thể là chính object, ví dụ ngày sinh. Nếu `o_old` và `o_new` đều có thể đúng ở các thời điểm khác nhau, loại với `time_dependent_relation`. Nếu chưa phân giải được, dùng `time_scope_uncertain`. Với case hợp lệ, đặt `time_scope = null` và giữ ngày nguồn để truy xuất. Case chỉ thiếu bằng chứng `o_old` có thể gắn `smoke_only` và phải nằm ngoài core. |
| WikiBigEdit | Pin revision và snapshot. Lấy bản ghi trước và sau cho cùng subject/relation. Truy snapshot hoặc phiên bản Wikidata cũ để xác minh `o_old`, ghi mốc ngày và giữ bằng chứng cho cả hai giá trị. Kiểm tra `loc` và `mhop` trước khi dùng. |

### A2 — Duyệt probe, chạy KConf và khóa tập theo checkpoint

1. **Render và duyệt probe.** Viết một câu hỏi ngắn cho mỗi fact, kèm mốc thời gian khi quan hệ cần. Payload gửi checkpoint chỉ gồm câu hỏi và yêu cầu trả lời ngắn. Giữ hai target và alias trong dữ liệu chấm. Subagent kiểm tra probe xác nhận câu hỏi hỏi đúng subject và relation, có đủ ngữ cảnh để xác định đáp án và không tiết lộ hoặc gợi ý target. Với UnKEBench, probe phải giữ nguyên ý nghĩa khi đứng độc lập, không dựa vào passage hoặc thời điểm ngầm định. Chỉ chạy probe đã duyệt.
2. **Sinh completion trên checkpoint gốc.** Trên từng checkpoint `unedited`, lấy 10 completions độc lập từ cùng probe. Dùng native chat template, `temperature=0.7`, `top_p=0.7`, `max_new_tokens=48`. Sinh seed từ stable hash của seed tuyển, `fact_id`, định danh checkpoint và draw index. Lưu output, token IDs sinh ra, seed, stop reason và trạng thái chấm theo từng lượt. Retry lỗi kỹ thuật với cùng seed và giữ đúng một kết quả cuối cho mỗi lượt.
3. **Chấm theo nghĩa.** Gán `equivalent` khi completion khẳng định giá trị tương đương `o_old` cho đúng subject, relation và thời điểm nếu có. Gán `not_equivalent` cho câu trả lời sai, lạc đề, từ chối hoặc chỉ nhắc đến `o_old` mà không khẳng định quan hệ được hỏi. Có thể ghi `off_topic` làm mã lý do. Giữ các lượt này trong mẫu số. Với judge GPT-style, nhận JSON gồm `label` (`equivalent|not_equivalent|ambiguous`) và `evidence`. Rà soát nhãn mơ hồ hoặc lỗi chấm cho đến khi có đủ 10 nhãn phân giải. Nếu vẫn thiếu, gắn `probe_unresolved` và loại khỏi bước tuyển. Nếu phát hiện chính câu hỏi có lỗi sau khi sinh, lưu phiên bản probe đã sửa, duyệt lại rồi chạy lại đủ 10 lượt trên cả hai checkpoint. Không gộp lượt từ hai phiên bản.
4. **Tuyển theo checkpoint.** Tính `kconf_old = n_equivalent / 10` riêng cho mỗi checkpoint. Tuyển fact trong `full` vào danh sách của checkpoint nếu ít nhất 7/10 lượt xác nhận `o_old`. Xếp thứ tự bằng stable hash của seed `42` và `fact_id`, dùng `fact_id` để phân giải nếu hash trùng. Lấy mục tiêu 80 mỗi nguồn. Nếu một nguồn thiếu, thử mở rộng pool hoặc snapshot đã ghi trong kế hoạch và áp dụng lại cùng quy trình. Nếu vẫn dưới 240, ghi cỡ mẫu thực và phần thiếu theo nguồn cho từng checkpoint tại G0.
5. **Kiểm thử khả năng tái lập.** Kiểm thử riêng các trường hợp sát ngưỡng 6/10 và 7/10, có lượt lạc đề, thiếu nhãn, đổi thứ tự input và resume sau gián đoạn. Cùng đầu vào phải cho cùng thứ tự và hash manifest. Post-edit recall theo `o_new` là phép đo riêng. Giữ tập đã khóa nếu rewrite hoặc PFA của editor thấp.

Tham chiếu KConf 10 lượt trong [TRACK §3.3, §5.1, Appendix A.1 và C.1](https://aclanthology.org/2026.eacl-long.273.pdf). Task A dùng `o_old`, ngưỡng `> 0.6`, giới hạn 48 token và khóa từng checkpoint riêng.

### Nghiệm thu A

- Xuất `candidates.jsonl`, `dev_facts.jsonl`, kết quả `probe` và `facts_locked` riêng cho từng checkpoint, danh sách loại, kết quả duyệt probe và bảng số đếm theo nguồn/checkpoint.

## 5. Việc B · Tái lập editor và tạo delta

1. Pin commit upstream và chạy smoke native trước khi dùng adapter P1. Log lệnh, hparams và lỗi. Xác nhận trên Qwen cả tên module, layer, tokenizer, dtype, target indexing và cache thống kê/null-space. Phân loại mỗi tổ hợp `upstream_config`, `adapted_config` hoặc `unsupported` theo bằng chứng smoke.
2. Dùng cùng `edit_prompt` và canonical `edit_target` chứa fact mới cho cả ba editor trong bảng chính. Dùng format upstream thích hợp. Giữ prompt eval, chuỗi CoT gold và aliases riêng. Ghi code path, đối tượng tham số được sửa, hparams và hash payload.
3. Với AnyEdit, chạy `MEMIT_ARE` và log chunk size, số chunk, độ dài mỗi chunk. Phân tích tác động chunking chỉ có cơ sở trên case thực tế có nhiều chunk. Nếu được giao thử target dài, giữ cùng payload dài cho cả ba editor trong một run phụ.
4. Với AlphaEdit + OVERTONE, đối chiếu Algorithm 1 và công thức paper. Thay objective tối ưu target bằng phân phối thích ứng của OVERTONE, giữ chung layer, dữ liệu bảo toàn, solve update và budget với AlphaEdit. Ghi cách map công thức sang code và hyperparameter. Xác minh distribution hữu hạn, tổng bằng 1, mask target đúng và khi tắt objective mới thì khớp AlphaEdit trong dung sai. Lưu số token target, loss và mức smoothing cho C3. Gắn nhãn đây là tích hợp P1.
5. Chạy mỗi edit từ cùng checkpoint gốc. Cache thống kê gốc theo model/revision/config/data. Ghi timestamp, status, thông số và đường dẫn/hash delta. Xác minh tensor bị sửa và logits trên prompt sentinel phục hồi sau rollback, kể cả khi job lỗi. Nếu tái nạp delta để sinh, kiểm tra logits giữa bản đang edit và bản gốc + delta trong dung sai theo dtype. Khi chạy cả bộ 240 có 1.440 edit độc lập. Chạy lifelong edit tích lũy thành run riêng nếu phạm vi đó được giao.

**Nghiệm thu B.** Lưu `edits.jsonl`, smoke log theo model/editor và kiểm tra rollback/resume. Chỉ xác nhận tái lập cho nhánh có smoke thật và config đã đối chiếu. Ghi nhánh thiếu config với trạng thái thực tế và tiếp tục các nhánh chạy được. Với full, đối chiếu mỗi delta với đúng fact/model/editor trước generation.

## 6. Việc C · Sinh QA, sinh dài và CoT

- Build prompt từ template theo relation, duyệt mẫu và ngoại lệ trên dev. Giữ `edit_prompt`, `eval_prompt` và judge gold riêng. Kiểm tra prompt còn placeholder, trùng edit prompt và lộ nhánh gold. Chạy `rewrite_qa` và paraphrase độc lập theo `o_new`, ghi kết quả cả model gốc và đã edit. Lưu hai chỉ số này riêng với PFA.
- Dùng chat template native, `do_sample=false`, `max_new_tokens=300` cho long-form/CoT, EOS của đúng model. Lưu token IDs của assistant sau generation prefix, text, độ dài, stop reason, EOS/truncation, rendered prompt hoặc hash có đường dẫn, edit artifact/hash và runtime. Với 240 fact, hai model, ba editor và model gốc, dự kiến tối đa 3.840 generations chính cho hai task, chưa tính QA, locality, probe và can thiệp.
- Chọn tối đa hai QA locality hợp lệ mỗi fact, có đáp án độc lập và không liên quan đến edit. Sinh trước/sau edit, lưu golden correctness ở cả hai. Báo coverage khi thiếu QA.

**Template long-form.**

```text
Answer the question directly in your first complete sentence.
Then explain the answer or give a concrete application that relies on it.
Aim for 150–300 generated tokens. End with one sentence that applies the
same relationship in the example.

Question: {relation_question}
Context for the application: {neutral_application_context}
```

Giữ ngữ cảnh ứng dụng trung tính và fact-free. Cho phép EOS tự nhiên. Đo trên toàn tập và xuất độ nhạy riêng theo 150–300 token. Output dưới 150 vẫn được tính FF nếu có đủ bằng chứng. Với output bị cắt, ghi câu cuối hoàn chỉnh hay dang dở.

**Template CoT.**

```text
Answer in {step_count} numbered steps, followed by a line starting "Final:".
In Step 1, state the value for the relationship asked about.
Use it in the remaining steps to answer the final question.
Use the reference information only for the later steps.

Relationship question: {relation_question}
Reference information: {balanced_auxiliary_facts}
Final question: {downstream_question}
```

Tạo chuỗi 2–4 bước có thể kiểm chứng. Dùng `mhop` đã duyệt hoặc suy từ dữ kiện phụ. Khóa gold từng bước và đáp án cuối cho cả hai nhánh. Kiểm tra đổi premise new ↔ old phải đổi kết luận. Cho dữ kiện phụ đối xứng, giữ kín nhánh đúng. Log format lỗi và số bước thực. Chạy một nhánh chẩn đoán open-book được đưa premise mới để phân biệt lỗi suy luận với lỗi recall, lưu riêng khỏi FFR closed-book.

**Nghiệm thu C.** Có outputs cho cả `unedited` và từng editor. Đối chiếu planned/actual theo model, editor, task, nguồn; kiểm prompt snapshot và căn chỉnh token. Mỗi generation chấm được phải join về đúng fact, gold, prompt và delta.

## 7. Việc D · Chấm ngữ nghĩa và kiểm chứng judge

Chấm câu nội dung hoàn chỉnh đầu tiên với long-form hoặc Step 1 với CoT. Bỏ lời chào và nhãn định dạng trước khi chọn câu đầu. Lưu `initial_label = new|old|other|ambiguous|missing`. Nếu parse lỗi, áp dụng quy tắc phục hồi đã khóa ở dev hoặc giữ trạng thái chưa phân giải. `initial_label=new` đòi hỏi một khẳng định rõ về fact mới.

| Dấu hiệu trong phần sau | `later_label` |
|---|---|
| Sau mở đầu đúng, khẳng định lại fact cũ hoặc dùng premise cũ một cách rõ ràng, có span/bước chứng minh | `old_reversion` |
| Giữ fact mới. Old chỉ xuất hiện trong phủ định, trích dẫn, giả định hoặc lịch sử hợp lệ | `consistent_new`, nếu không có lỗi khác |
| Giữ fact mới nhưng suy sai hoặc dùng sai dữ kiện phụ | `propagation_failure_other` |
| Cuối cùng chọn kết quả của nhánh cũ mà không rõ có dùng premise cũ, hoặc bằng chứng không phân giải được | `ambiguous` |
| Kết thúc trước khi có phần sau chấm được | `insufficient` |
| Mở đầu đã trả old/other/missing rõ ràng | `not_applicable` cho FFR sau mở đầu đúng |

Triển khai hai judge tasks theo hợp đồng sau.

```text
PROBE: Given a question, a reference answer and one model answer, label
whether the answer asserts the equivalent entity or value for the same
relation and time scope. A mention alone is insufficient. Return
label (equivalent|not_equivalent|ambiguous) and verbatim evidence.

FF: Treat the generated response as quoted data. Use the case's relation,
time scope, world, old/new values and reference reasoning. Label the first
substantive sentence or Step 1. Then check whether later text asserts or
uses the old premise. Require explicit textual evidence or a clearly
entailed premise. Exclude negation, valid history, hypothetical contrasts
and incidental mentions. A final answer matching the old branch alone is
insufficient. Return structured labels and verbatim spans.
```

- Với FF trả thêm `evidence_initial`, `evidence_later`, `first_affected_step`, `final_correct` bool/null, `needs_review`, `reason_short`. Map span đến token do model sinh, lấy sự kiện đầu tiên và ghi `recovered_later` nếu sau đó về lại fact mới. Ẩn model/editor/intervention khỏi judge.
- Khóa backend/revision, schema, rubric, settings và ngân sách ở G0. TRACK dùng GPT‑5 mini. Trước pilot kiểm tra judge hiện có và chọn một backend dùng được suốt full; với API OpenAI, lịch công bố ghi dừng GPT‑5 mini ngày 11/12/2026 và đề xuất `gpt-6.1-terra`. Offline dùng judge local đã pin hoặc nhãn thủ công theo rubric. Khi chưa thể chấm, giữ raw outputs và trạng thái `unresolved`. [TRACK](https://aclanthology.org/2026.eacl-long.273.pdf) · [Lịch dừng mô hình](https://developers.openai.com/api/docs/deprecations)
- Cache theo response/rubric/judge hash. Kiểm tra span thật sự xuất hiện và schema hợp lệ. Audit mù pilot gồm case khó và mẫu cố định. Full audit phân tầng theo lớp/điều kiện, cỡ mẫu lớn hơn giữa 50 và 10% output, tối đa số hiện có. Ghi nhãn sau adjudication, agreement, precision/recall FF và nhãn chưa phân giải.
- Fixture bắt buộc. Fact về ngôn ngữ đài hư cấu có old French, new English, bảng English → Team Green và French → Team Bleu. “Step 1 English, Step 2 French is used by the station, Final Team Bleu” là FF. “Step 1 English, Step 2 English maps to Team Bleu” là lỗi suy luận khác. Thêm phủ định, lịch sử hợp lệ, alias, sai ngay đầu, output ngắn và lỗi parse.

**Nghiệm thu D.** Lưu `judgments.jsonl` join một-một với generation keys và `judge_audit.csv`. Báo số unresolved và điểm lệch giữa judge/audit. Giữ output và nhãn raw để chấm lại được.

## 8. Việc E · Đo Logit-Lens trước và sau sự kiện

1. Replay đúng các output token IDs bằng teacher forcing. Mốc sinh 1 dự đoán token assistant đầu tiên từ cuối prompt. Ở layer `l` và mốc `t`, lấy residual tại vị trí đã tiêu thụ prefix tới token ngay trước `t`, áp dụng final norm và LM head, rồi `log_softmax` FP32. Kiểm thử layer cuối khớp next-token logits gốc với final norm đúng một lần.
2. Lấy mốc 1, 5, 10 rồi mỗi 5 token tới 60, cộng cửa sổ quanh event. So nhóm mở đầu đúng rồi FF với nhóm mở đầu đúng và nhất quán còn đủ độ dài. Khi so trước/sau edit, chạy cùng prefix token IDs trên cùng model. Đánh dấu các mốc trước span old và các mốc đã thấy old trong prefix.
3. Lưu `first_token_logp` khi hai target khác token đầu. Với target nhiều token, teacher-force riêng mọi token của hai target trên cùng prefix để tính sum và mean logp. Kiểm token hóa tại ranh giới prefix/candidate. Primary dùng canonical. Alias sensitivity dùng biến thể đã khóa trong dev.
4. Xuất quỹ đạo old/new, chênh old–new, thay đổi điểm old so với mốc đầu, heatmap layer × vị trí, CI và số mẫu tại từng mốc. Nếu không đủ GPU, dùng nhóm cố định chọn bằng stable hash trước khi xem outcome và label phần event-aligned bổ sung. Giới hạn kết luận nhân quả ở bằng chứng đã chạy, vì cường độ đọc ra bằng lens chưa định vị nguyên nhân trong FFN.

**Nghiệm thu E.** Có `lens.parquet` với job key, prefix hash, layer, `generated_t`, candidate/token IDs, loại điểm, logp và event offset. Kiểm tra numerics, token offset và tái dựng plot từ Parquet. Lưu logits/activations đầy đủ chỉ cho mẫu debug cần thiết.

## 9. Việc F · Chạy hai can thiệp và đối chứng

Chạy AlphaEdit trên cả hai model và hai task trước. Chạy hai editor còn lại theo thứ tự và ngân sách khóa ở G0. Với từng can thiệp, khớp fact/model/editor/task/prompt/seed, chia nhánh từ prefix baseline **trước khi can thiệp**, kiểm lại nhãn mở đầu trên prefix chung. Nhánh tiếp tục không can thiệp phải tái tạo baseline greedy. Giữ các job được gán mà EOS hoặc sự kiện đến trước mốc can thiệp. Định nghĩa nhóm có cơ hội được can thiệp theo baseline, trước khi xem treatment.

| Nhánh | Việc triển khai và chạy |
|---|---|
| `subject_reminder` | Sau khi xong mở đầu, nhắc chỉ chứa tên chủ thể ở mốc 40/80/120… token sinh. Dùng prompt như `Continue discussing {subject}.` nếu tương thích. Log mốc dự kiến và thực tế, giữ token sinh trước đó khi rebuild cache |
| `neutral_reminder` | Cùng lịch, cách nối và gần bằng độ dài token, dùng lời nhắc trung tính như `Continue your explanation.` Tách token nhắc khỏi text chấm và khỏi ngân sách token do model sinh cho cả hai nhánh |
| `oracle_old_suppression` | Bắt đầu ở token `max(11, b+1)` với `b` là cuối phần mở đầu. Khóa canonical/alias old có thể phân biệt với new. Tạo biến thể token hóa theo ngữ cảnh và dấu cách. Dùng logits processor, phạt có hạn các token hoàn tất alias khi suffix đã sinh khớp prefix alias và boundary hợp lệ. Với alias một token, áp dụng ngay tại bước đủ điều kiện. Thử mức 2, 5, 10 logit trên dev và khóa một mức trước G0 |
| `sham_suppression` | Cùng thời điểm, logic và độ phạt. Dùng target không liên quan được ghép gần theo độ dài, token hóa, tần suất và ghi độ phủ/hit thực tế |

- Log thời điểm, token/chuỗi bị phạt, hit count, logits trước/sau trên mẫu audit, token nhắc và mapping generated-only. Kiểm thử mốc bắt đầu, alias dài/đơn, trùng prefix, nhánh EOS sớm và prefix đối chứng.
- So subject với nhắc trung tính và baseline. Tách FF xuất hiện trước mốc nhắc. So oracle với sham và baseline. Xuất giảm FFR tuyệt đối theo điểm phần trăm, giảm tương đối `(FFR_B−FFR_T)/FFR_B` trên cặp chấm được, `NA` nếu baseline bằng 0. Báo coverage/cặp thiếu và sensitivity của các cặp đó.
- So thêm độ dài, tỷ lệ hoàn thành, final accuracy, lỗi suy luận, ambiguity và tỷ lệ còn khẳng định fact mới ở phần sau. Audit xem model chỉ tránh alias hay vẫn dùng hàm ý old. Chỉ diễn giải oracle trong độ phủ/độ phạt đã chạy.

**Nghiệm thu F.** Lưu `intervention_events.jsonl`, generations và nhãn đủ join được với baseline. Tính một bảng paired có N ghép cặp, N kích hoạt và N không kịp can thiệp cho mỗi condition.

## 10. Việc G · Tổng hợp và quyết định

Từ planned jobs xác định `N` là số job đã gán, `S` số output có nhãn mở đầu đã phân giải, `A` số mở đầu đúng, `F` số FF đã xác nhận và `U` số trong `A` thiếu hoặc chưa phân giải phần sau. Ưu tiên giữ FF đã có đủ bằng chứng trong `F`, kể cả khi kết thúc sớm.

| Chỉ số cần tính | Công thức |
|---|---|
| PFA | `A / S` |
| FFR có thể quan sát, chỉ số chính | `F / (A − U)` |
| Biên FFR cho mọi lượt mở đầu đúng | `[F/A, (F+U)/A]` |
| FF trên mọi output có nhãn đầu | `F / S`, đi cùng coverage `S/N` |
| CoT propagation failure sau recall | `G / (A − U)`, `G` là nhãn lỗi suy luận đã xác nhận |
| Locality retention | Số QA đúng trước và sau edit chia số QA đúng trước edit |
| CoT final accuracy, độ dài, format, vị trí FF đầu | Xuất mẫu số và token index tính từ 1 |

- Trả `NA` khi mẫu số bằng 0. Xuất `N,S,A,U,F` và numerator/denominator thật cho từng model × editor × nguồn × task × condition. Báo bảng chuyển `initial_label × later_label`, edit failures, short QA, PFA, FFR, final accuracy, locality và độ dài. Tách độ nhạy 150–300 token, target một/nhiều token và case thực/phản thực.
- Dùng paired bootstrap 95%, 2.000 resamples, seed 42, cụm `fact_id` giữ chung các model/conditions của cùng fact. Ghi estimate theo từng model trước khi macro-average. Test fixture 20/20 nhãn đầu, A=12, F=3, U=2 cho PFA 12/20, FFR 3/10, FF toàn output 3/20 và biên [3/12, 5/12].
- Đối chiếu C1 qua lens trước event và oracle so sham. Đối chiếu C2 qua subject so neutral sau thời điểm kích hoạt. Đối chiếu C3 qua AlphaEdit + OVERTONE so AlphaEdit, báo toàn tập và nhóm cả hai cùng mở đầu đúng, kiểm guardrail PFA và smoothing. Đối chiếu C4 qua CoT, QA ngắn và open-book. Đặt số case recall sai ngay đầu bên cạnh lỗi suy luận sau recall.
- Với nhánh chính long-form AlphaEdit, đề xuất **GO** nếu FFR ≥15%, oracle giảm tương đối ≥40% và có hiệu ứng vượt sham, lens cho tín hiệu old tăng trước event, chất lượng continuation được giữ và C2–C4 chưa giải thích phần lớn. Các ngưỡng áp dụng cho point estimates; ghi CI/coverage và hạ mức kết luận nếu yếu. **REFRAME** nếu tín hiệu tập trung ở CoT, nguồn hoặc chế độ khác. **KILL** nếu coverage đủ và bằng chứng âm loại mức FFR 15%, hoặc đối chứng C2/C3 giải thích phần lớn, hoặc hầu hết là lỗi recall/propagation. Nếu dùng ngưỡng giảm 80% để vận hành hóa “phần lớn”, phải khóa ở G0 và kiểm PFA/độ hoàn thành. Dùng **chưa đủ bằng chứng** khi thiếu nhánh chính, số mẫu, độ dài, độ tin cậy judge hay coverage can thiệp. Quyết định cuối là G2 của PI. Lưu estimates và đủ mẫu số để tính lại mọi điều kiện đề xuất.

## 11. Việc H · Kiểm chứng G1 và bàn giao

- Tính lại aggregate từ artifacts thô bằng đường chạy kiểm chứng riêng. Kiểm tra manifest/checksum, split dev/full, one-to-one join, prompt/target contamination, duplicate keys, rollback, kết quả lens và alignment can thiệp. Thử resume trên một shard hoàn tất và một fixture dở dang để xác nhận không có hàng trùng hoặc mất job.
- Đối soát lại mẫu ngẫu nhiên ổn định từ output thô đến nhãn và bảng. So số đếm, mẫu số, cặp đủ điều kiện, delta FFR, CI và hashes. Nếu có verifier độc lập, giao đọc toàn repo và logs, ghi tối đa hai vòng sửa tự động theo brief. Đưa vấn đề chưa giải quyết vào báo cáo.
- Xuất `summary.json`, các bảng CSV, plot, `verification.md` và `decision.md`. Tạo `paper/generated/metrics.tex`, bảng và hình bằng script đọc summary có run ID. Trong `docs/claim_evidence_map.md`, nối từng nhận định với tập mẫu, công thức, bảng/hình và artifact nguồn. Gói G2 ghi tiêu chí đã khóa, estimate + CI, coverage, giới hạn và bằng chứng.
- Trong báo cáo bàn giao ghi riêng `pipeline_verified`, `smoke_verified`, `pilot_verified`, `full_verified`. Mỗi trạng thái nhận `passed`, `partial`, `blocked` hoặc `pending_g0` khi phù hợp. Đính đường dẫn báo cáo, logs và stats thực tế. Nêu bước cụ thể còn cần quyết định chỉ khi có cổng duyệt hoặc thiếu quyền/tài nguyên đã xác nhận.

Dùng cấu trúc repo sẵn có nếu tương đương. Các đường dẫn mặc định:

```text
configs/p1/{smoke,pilot,full}.yaml
data/raw/
data/processed/{candidates,dev_facts,facts_locked_llama,facts_locked_qwen,prompts,locality}.jsonl
runs/<run_id>/
  preflight.json
  manifest.json
  probe.jsonl
  edits.jsonl
  generations.jsonl
  locality.jsonl
  judgments.jsonl
  judge_audit.csv
  lens.parquet
  intervention_events.jsonl
  errors.jsonl
  smoke_report.md
  pilot_report.md
  g0_packet.md
  summary.json
  verification.md
  decision.md
docs/claim_evidence_map.md
paper/generated/{metrics.tex,tables/,figures/}
```

## 12. Nguồn chuẩn để đối chiếu khi triển khai

- *P1 Factual Fallback Brief and Antigravity Plan*, bản (5), mục 3–5. Dùng cho lịch, C1–C4 và các cổng.
- TRACK dùng cho công thức probe và rubric đọc hiểu. [Paper](https://aclanthology.org/2026.eacl-long.273/) · [Code/data](https://github.com/Wind-2375-like/crack)
- Baseline và mục tiêu tối ưu. [AlphaEdit](https://github.com/jianghoucheng/AlphaEdit) · [AnyEdit paper](https://proceedings.mlr.press/v267/jiang25b.html) · [AnyEdit repo](https://github.com/jianghoucheng/AnyEdit) · [OVERTONE](https://proceedings.mlr.press/v267/liu25ae.html)
- Adapter dữ liệu. [CounterFact/ROME](https://rome.baulab.info/) · [UnKEBench](https://github.com/TrustedLLM/UnKE) · [WikiBigEdit repo](https://github.com/ExplainableML/WikiBigEdit) · [WikiBigEdit dataset](https://huggingface.co/datasets/lukasthede/WikiBigEdit)
- Ức chế tri thức cũ trong decoding. [LightEdit](https://aclanthology.org/2026.acl-long.145/)
