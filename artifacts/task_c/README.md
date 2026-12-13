# Task C · Bộ prompt dự thảo G0

Phạm vi gồm 80 CounterFact và 80 UnKEBench cho mỗi checkpoint. Hai tệp prompt chứa 320 mục fact–checkpoint và 1.600 prompt, đủ `rewrite_qa`, `paraphrase_qa`, `long_form`, `cot` và `locality`. Khóa nối là `(checkpoint, fact_id)`.

| Checkpoint | Prompt | Gold |
|---|---|---|
| Llama 3 8B Instruct | [prompts_llama.jsonl](prompts_llama.jsonl) | [gold_llama.jsonl](gold_llama.jsonl) |
| Qwen2.5 7B Instruct | [prompts_qwen.jsonl](prompts_qwen.jsonl) | [gold_qwen.jsonl](gold_qwen.jsonl) |

Mỗi dòng prompt có snapshot văn bản, checkpoint/revision, nguồn, relation, phiên bản và kết quả dev theo relation. Câu hỏi gốc đã duyệt được giữ nguyên trong rewrite QA. Ở 80 fact mỗi checkpoint, câu hỏi gốc cũng chính là `edit_prompt`. Cờ `probe_matches_edit_prompt` ghi lại trường hợp đó. Rewrite QA có chỉ dẫn trả lời ngắn riêng, còn paraphrase được viết lại với cùng định danh, phạm vi và mức chi tiết.

Locality dùng một câu kiểm soát độc lập với gold riêng trên mỗi fact. Bộ hiện tại dùng chung câu hỏi số cạnh của hình lục giác, nên coverage là 320/320 mục fact–checkpoint với một câu duy nhất. Chỉ số locality của bộ này đo tính ổn định trên câu kiểm soát đó.

CoT chọn vị trí đầu tiên khác nhau giữa hai cách viết chuẩn sau khi quy về chữ A–Z. Tệp gold lưu giá trị và aliases của Step 1, dạng chuẩn hóa cho Step 2 và chữ cái cuối cho từng nhánh. Chấm nghĩa của Step 1, sự truyền đúng giá trị và chữ cái cuối riêng. Nếu model dùng alias, kiểm phép chọn chữ theo cách viết model thực sự đã dùng. Open-book cung cấp premise mới và chỉ phục vụ chẩn đoán.

Sinh bằng chat template native, greedy, 300 token tối đa cho long-form/CoT và 48 cho QA/locality. Giữ cùng prompt cho model gốc và mỗi editor. Với đủ ba editor, quy mô dự kiến là 960 edit và 6.400 lượt sinh năm dạng, gồm 2.560 lượt long-form/CoT. Full baseline đã hoàn tất 1.600/1.600 lượt sinh. Các lượt sau edit chưa bắt đầu.

[Kết quả full baseline](../../runs/task_c_full_001/report.md) · [Báo cáo dev](../../runs/task_c_full_dev_004/report.md)
