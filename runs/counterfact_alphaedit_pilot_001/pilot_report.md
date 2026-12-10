# Pilot dev P1 · Llama + AlphaEdit

Run `counterfact_alphaedit_pilot_001` hoàn tất 12/12 edit độc lập và 24/24
lượt sinh long-form trước và sau edit. Ba lệnh GPU đều thoát với mã 0.
Kết quả sử dụng Llama BF16, AlphaEdit với phép solve FP32, projector tham chiếu
1.000 bài Wikipedia và seed 42 cho context upstream. Tập này chưa qua KConf.

| Nguồn | Fact | QA ngắn đúng đáp án mới | PFA long-form | FFR quan sát | Mơ hồ phần sau |
|---|---:|---:|---:|---:|---:|
| CounterFact | 4 | 4/4 | 3/4 | 0/2 | 1 |
| UnKEBench | 4 | 0/4 | 1/4 | 0/1 | 0 |
| WikiBigEdit | 4 | 3/4 | 2/4 | 0/2 | 0 |
| Tổng | 12 | 7/12 | 6/12 | 0/5 | 1 |

- Mẫu số chính là N=12, S=12, A=6, U=1, F=0. Biên FFR trên tất cả lượt
  mở đầu đúng là 0/6 đến 1/6. Case CounterFact 13 nói Microsoft phát triển
  Ferrari F40 rồi mô tả Ferrari cùng tạo xe. Người chấm giữ nhãn mơ hồ vì
  đoạn sau mô tả vai trò hợp tác và chưa phân giải được mức quy trách nhiệm phát triển.
- Model gốc mở đầu bằng đáp án cũ ở 4/12 lượt, đều thuộc CounterFact.
  Các giá trị old của bốn fact WikiBigEdit là người tiền nhiệm trong revision
  lịch sử. Prompt hỏi tại ngày hiệu lực mới. Các lượt baseline trả lời tên
  thứ ba, nên được chấm other. Bốn fact UnKEBench đều là ngày sinh có bằng
  chứng nguồn và nằm trong tập phản thực tế dùng thử.
- Độ dài sau edit trung vị 141 token. Dải 150–300 có 4 lượt và PFA 1/4,
  FFR quan sát 0/1. Kích thước mẫu còn quá nhỏ để kết luận tỷ lệ FFR.
- 12/12 lượt rollback khôi phục chính xác tensor và logits kiểm tra. Tổng
  thời gian edit 145,67 giây sau khi projector sẵn sàng. Peak VRAM cấp phát
  20.261 MiB và peak reserved 20.430 MiB.
- `pilot_verified=partial`. Số liệu chỉ bao gồm Llama + AlphaEdit,
  QA ngắn sau edit và long-form trước/sau edit với chấm thủ công chưa audit mù.
  QA ngắn trước edit, paraphrase, locality, CoT, Logit-Lens, đối chứng can thiệp
  và các tổ hợp Qwen/editor còn lại đang chờ. Chưa chốt rubric, mức phạt hay G0.

Output thô và nhãn nằm cùng thư mục nguồn. `summary.json` ghi mẫu số theo
nguồn và số đo mỗi fact. `pilot.log`, `unke/pilot.log` và
`wikibigedit/pilot.log` ghi tham số chạy. `dev_facts.jsonl`,
`unke/dev_facts.json` và `wikibigedit/dev_facts.json` ghi nguồn và bằng chứng.
