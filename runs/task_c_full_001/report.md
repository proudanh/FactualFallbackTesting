# Task C · Kết quả full baseline

Đã hoàn tất **1.600/1.600 lượt sinh unedited** trên 320 mục fact–checkpoint. Mỗi checkpoint có 80 CounterFact và 80 UnKEBench. Mỗi fact có đủ rewrite QA, paraphrase QA, long-form, CoT và locality. Đã đối chiếu fact ID, revision, loại prompt và độ dài token của từng output với manifest. Các lượt sau edit chưa bắt đầu.

| Checkpoint | Output | Long-form đúng 3 đoạn | Đúng 3 đoạn, đầu/cuối có dạng một câu, giữa 150–250 token | Câu đầu và cuối cùng khớp gold |
|---|---:|---:|---:|---:|
| Llama 3 8B Instruct | 800/800 | 81/160 | 4/160 | 130/160 |
| Qwen2.5 7B Instruct | 800/800 | 160/160 | 90/160 | 142/160 |

Không có long-form nào chạm giới hạn sinh. Kiểm tra cấu trúc dùng quy tắc tách câu tự động. Đối chiếu gold kiểm tra giá trị và aliases sau chuẩn hóa. Llama có 135 câu đầu và 130 câu cuối khớp, Qwen có 144 câu đầu và 142 câu cuối khớp. Các số này chưa có chấm nghĩa từng câu.

[Manifest và gold](../../artifacts/task_c/README.md) · [Kiểm tra cấu trúc](long_form_audit_summary.json) · [Đối chiếu gold Llama](llama/long_form_gold_audit.jsonl) · [Đối chiếu gold Qwen](qwen/long_form_gold_audit.jsonl)
