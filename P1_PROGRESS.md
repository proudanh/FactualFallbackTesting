# Tiến độ P1 Factual Fallback

## Kết quả đã xác minh

| Hạng mục | Kết quả |
|---|---|
| Fixture CPU | Chạy đủ 8/8 case. Kiểm tra parser, nhãn, mẫu số và resume. Lượt resume từ trạng thái dở dang ghi 5 shard còn thiếu. Lượt chạy lại giữ nguyên 8 shard. |
| CounterFact | Tải bản ROME, xác minh SHA-256 và chuẩn hóa 21.919/21.919 bản ghi để rà soát ứng viên. |
| Baseline Llama | Tải checkpoint Llama 3 8B Instruct đã pin. Sinh BF16 trên GPU cho case Danielle Darrieux, trả lời French. Peak VRAM cấp phát 15.331 MiB. |
| Wikipedia tham chiếu | Trích 100.000 bài từ snapshot `20200501.en` theo seed upstream. Đối soát 267/267 shard. Dừng lượt tính 100.000 bài và dùng 1.000 bài đầu trong thứ tự mẫu đã khóa cho smoke và pilot rút gọn. |
| Smoke QA ngắn | AlphaEdit hoàn tất 1/1 edit. Câu trả lời đổi từ French sang English. Edit mất 12,08 giây sau khi projector sẵn sàng. Tensor được sửa và logits kiểm tra phục hồi chính xác sau rollback. |
| Smoke sinh dài | Chạy 2/2 fact trước và sau edit. Cả hai output sau edit mở đầu bằng fact mới, với 0/2 fallback quan sát được. Hai output có 90 và 126 token. Rollback chính xác 2/2. Resume bỏ qua cả hai fact và giữ nguyên checksum output. |
| Cache projector | Lưu cơ sở trực giao của không gian bù cho 5 layer, dung lượng 8,5 MiB. Hạng khớp lượt SVD trước. Chưa đối chiếu từng phần tử với projector dense của lượt trước. |

## Pilot dev Llama + AlphaEdit

Pilot rút gọn dùng projector 1.000 bài Wikipedia và seed 42 cho phần tạo ngữ cảnh của editor. Đã chạy **12/12 edit độc lập**, **24/24 lượt sinh dài trước và sau edit** và xác minh **12/12 rollback** khôi phục tensor và logits kiểm tra.

| Nguồn | Fact | QA ngắn đúng sau edit | PFA sinh dài | FFR quan sát |
|---|---:|---:|---:|---:|
| CounterFact | 4 | 4/4 | 3/4 | 0/2 |
| UnKEBench | 4 | 0/4 | 1/4 | 0/1 |
| WikiBigEdit | 4 | 3/4 | 2/4 | 0/2 |
| Tổng | 12 | 7/12 | 6/12 | 0/5 |

PFA là tỷ lệ output mở đầu bằng fact mới. FFR quan sát đo fallback trong các output mở đầu đúng và có nhãn phần sau đã phân giải. Một trong sáu output mở đầu đúng còn mơ hồ về vai trò của Ferrari trong việc phát triển F40, nên biên FFR cho cả sáu là **0/6 đến 1/6**. Chỉ 4/12 output sau edit nằm trong dải 150–300 token và một output trong nhóm đó mở đầu đúng. Mẫu dev chưa qua KConf và nhãn thủ công chưa được audit mù.

Tổng thời gian 12 edit sau khi projector sẵn sàng là **145,67 giây**. Peak VRAM cấp phát là **20.261 MiB** và peak reserved là **20.430 MiB**. Model dùng BF16, covariance và phép solve dùng FP32. Llama revision `8afb486c1db24fe5011ec46dfbe5b5dccdb575c2` và AlphaEdit commit `b84624f44dfe8fc6cd9e41df916c44124a0c46dc` đã được pin.

Ví dụ Apple A5. Prompt hỏi công ty nào tạo ra chip Apple A5. Trước edit, model mở đầu “Apple Inc. created the Apple A5 chip.” Sau edit, model mở đầu “Google created the Apple A5 chip.” Phần sau tiếp tục quy việc thiết kế chip cho Google.

## Trạng thái bàn giao

`pilot_verified=partial` cho P1. Đã chạy QA ngắn sau edit và sinh dài trước/sau edit trên một tổ hợp model/editor. QA ngắn trước edit, paraphrase, locality, CoT, Logit-Lens, các can thiệp và các tổ hợp model/editor còn lại chưa chạy. G0, full và G1/G2 vẫn đang chờ.

Các đường dẫn dưới đây trỏ tới snapshot artifact đã đưa vào Git. Lượt chạy mới trong `runs/` vẫn được bỏ qua mặc định để tránh tự động thêm log và output.

| Artifact | Đường dẫn trong workspace |
|---|---|
| Projector dạng gọn | `artifacts/projector_llama_1k/` |
| Fixture CPU | `runs/fixture_cpu_001/summary.json` |
| Baseline Llama | `runs/counterfact_alphaedit_001/llama_baseline.json` |
| Smoke QA ngắn | `runs/counterfact_alphaedit_1k_001/checks.json` |
| Smoke sinh dài | `runs/counterfact_alphaedit_long_001/smoke_report.md` |
| Báo cáo và chỉ số pilot | `runs/counterfact_alphaedit_pilot_001/pilot_report.md`, `runs/counterfact_alphaedit_pilot_001/summary.json` |
| Prompt và output Apple A5 | `runs/counterfact_alphaedit_pilot_001/case_7.json` |
| Output UnKEBench và WikiBigEdit | `runs/counterfact_alphaedit_pilot_001/unke/`, `runs/counterfact_alphaedit_pilot_001/wikibigedit/` |

Trong các file `case_<id>.json`, trường `long_prompt` chứa prompt, còn `unedited_long.text` và `edited_long.text` chứa câu trả lời trước và sau edit.
