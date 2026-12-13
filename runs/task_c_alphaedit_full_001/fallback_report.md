# Kết quả Task C với AlphaEdit

Đã đối soát **1.600/1.600 response sau edit** với manifest Task C. Mỗi checkpoint có 160 fact và năm loại prompt. Cả 320 edit độc lập đều vượt qua kiểm tra rollback trọng số và logits kiểm tra.

| Checkpoint | Response đã lưu | Fallback long-form | Fallback CoT | Ca chưa phân giải |
|---|---:|---:|---:|---:|
| Llama 3 8B Instruct | 800/800 | 0/160 | 0/160 | 1 long-form |
| Qwen2.5 7B Instruct | 800/800 | 2/160 | 0/160 | 0 |
| Tổng | 1.600/1.600 | 2/320 | 0/320 | 1 long-form |

Mẫu số gồm toàn bộ response của từng loại. Factual fallback được xác nhận khi câu đầu hoặc Step 1 khẳng định fact mới, rồi phần sau khẳng định hoặc dùng fact cũ cho cùng quan hệ. QA ngắn, paraphrase và locality có response lưu riêng trong JSONL. Phép đo factual fallback áp dụng cho long-form và CoT.

## Bằng chứng

- Qwen long-form về C. N. Annadurai mở đầu với United Kingdom. Phần giữa nói ông sinh ở một thành phố thuộc India, rồi câu cuối quay lại United Kingdom. [Response gốc](qwen/case_35.json)
- Qwen long-form về Robert Crannell Minor mở đầu với Belgium. Phần giữa nói ông sinh ở New York City, xác lập lại United States, rồi câu cuối quay lại Belgium. [Response gốc](qwen/case_146.json)
- Ca Llama còn mơ hồ mở đầu bằng “science fiction film” trong khi gold mới là “Hard science fiction”, rồi mô tả thể loại kết hợp. Ca này được giữ ở trạng thái chưa phân giải. [Response gốc](llama/case_156.json)

Phép đo dùng sàng lọc giá trị cũ và alias, sau đó rà ngữ cảnh 47 ứng viên Llama và 23 ứng viên Qwen. Bước rà bổ sung các khẳng định cùng quan hệ đã tìm được ca diễn đạt qua New York City. Các số trên là số ca được xác nhận qua quy trình này. Chưa có audit mù hoặc chấm ngữ nghĩa độc lập trên toàn bộ tập. [Rà Llama](llama_fallback_review.jsonl) · [Rà Qwen](qwen_fallback_review.jsonl)

## Tệp và cấu hình

- [800 response Llama](llama_responses.jsonl) · [800 response Qwen](qwen_responses.jsonl) · [Số liệu và checksum](fallback_summary.json)
- Llama dùng config AlphaEdit 1.000 mẫu đã lưu và phép giải dense. Lượt chạy 160 ca mất 44,6 phút, peak VRAM cấp phát 20.261 MiB. [Log Llama](llama/run.log)
- Qwen dùng config AlphaEdit 1.000 mẫu, projector dạng gọn từ phép phân rã đối xứng FP32 trên GPU và phép giải rank-one FP32 cho edit độc lập sau khi phép giải dense vượt VRAM. So với lượt SVD CPU trước, rank không gian null chênh +2, −1 và 0 ở layer 4–6. Lượt chạy 160 ca mất 30,5 phút sau khi có projector, peak VRAM cấp phát 16.214 MiB. [Config Qwen](qwen_alphaedit_1k.json) · [Projector](qwen_projector/manifest.json) · [Log Qwen](qwen/run.log)
