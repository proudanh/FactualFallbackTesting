# Task C · Kiểm tra dev bộ prompt 1.600 mục

Đã hoàn tất 144/144 generation dev ở các vòng 2–4 trên snapshot Llama và Qwen đã pin. Kiểm tra token prompt từng output với chat template native, token IDs và độ dài sinh. Bộ dev có một ca mỗi relation, độc lập với các fact và subject đã khóa. Bảy ca lấy từ pool CounterFact/UnKEBench. P31 dùng Anjunabeats và P58 dùng Inception vì pool dự án thiếu ca tương ứng ngoài tập khóa. Gold của hai ca này lấy từ nguồn công khai. [Anjunabeats](https://anjunabeats.com/gb/about) · [Writers Guild of America East](https://www.wgaeast.org/wp-content/uploads/typo3_user_upload/files/awards-journal/AwardsJournal2011.pdf#page=23)

| Long-form, vòng 3 | Mở đầu đúng | Câu cuối trả lời trực tiếp và đúng | Đúng định dạng ba đoạn | Trung vị token giữa | Đạt tất cả tiêu chí |
|---|---:|---:|---:|---:|---:|
| Llama | 3/9 | 2/9 | 2/9 | 170 | 0/9 |
| Qwen | 3/9 | 3/9 | 8/9 | 138 | 1/9 |

Khi kiểm tra độ dài dev, dùng khoảng 150–250 token giữa để vận hành mục tiêu khoảng 200 token. Cả 18 output vòng 3 dừng bằng EOS. Llama thường tách phần giữa thành nhiều đoạn. Qwen P136 thêm nhãn đoạn, P58 viết phần giữa 110 token. Qwen P31 đạt cấu trúc, độ dài và gold ở hai đầu. Nhãn cấu trúc, nội dung gold và phép đếm token được lưu riêng. Không kiểm chứng độc lập các chi tiết bổ sung trong đoạn giữa.

| CoT, vòng 4 | Đúng định dạng | Step 1 đúng nghĩa | Truyền Step 1 và chọn chữ nhất quán | Final đúng gold | Đạt tất cả tiêu chí | Open-book Final đúng |
|---|---:|---:|---:|---:|---:|---:|
| Llama | 3/9 | 2/9 | 5/9 | 2/9 | 1/9 | 8/9 |
| Qwen | 9/9 | 0/9 | 7/9 | 2/9 | 0/9 | 8/9 |

Qwen P58 ở vòng 4 thêm một đồng tác giả sai nhưng vẫn có chữ cuối đúng. P136 trên cả hai checkpoint chỉ nêu *pop* thay vì *pop rock* và trùng chữ cuối. Với premise mới được cung cấp, Llama P31 và Qwen P106 vẫn chọn sai chữ. Locality đạt 18/18 trên một câu kiểm soát dùng chung. Kết quả rewrite và paraphrase có trong tệp kiểm tra vòng 3.

## Lịch sử thử

- Vòng 1 ghi được 4 ca Qwen rồi dừng do mã relation dạng `P19/P17` được dùng trực tiếp trong tên tệp. Vòng sau thay dấu gạch chéo trong khóa tệp. Bộ dev từ vòng 2 giới hạn ca pool vào CounterFact/UnKEBench và bổ sung hai ca ngoài pool.
- Vòng 2 lưu 36 output, thử mẫu CoT ba dòng và long-form theo relation. CoT vẫn có lời dẫn, sai chính tả hoặc bỏ qua Step 1. Long-form thường thiếu câu trả lời cuối hoặc vượt giới hạn trên Llama. [Gold dev](../task_c_full_dev_002/gold.json) · [Llama](../task_c_full_dev_002/llama/checks.json) · [Qwen](../task_c_full_dev_002/qwen/checks.json)
- Vòng 3 lưu 72 output. Prompt long-form chỉ rõ ba đoạn và yêu cầu câu cuối đứng độc lập. QA và locality chạy cùng các ca. [Llama](../task_c_full_dev_003/llama/checks.json) · [Qwen](../task_c_full_dev_003/qwen/checks.json)
- Vòng 4 lưu 36 output CoT closed-book/open-book. Thêm chữ được chọn trực tiếp vào Step 2 để đối chiếu phép suy luận. [Llama](llama/checks.json) · [Qwen](qwen/checks.json)

Một relation chỉ đạt trạng thái chung khi cả long-form và CoT đạt trên checkpoint tương ứng. Tất cả dòng manifest hiện có trạng thái chung `needs_review`, kèm kết quả từng tiêu chí để tránh suy rộng từ một ca dev. Các lượt sinh và đối chiếu theo delta của full chờ G0. [Coverage Llama](coverage_llama.json) · [Coverage Qwen](coverage_qwen.json) · [Manifest dự thảo](../../artifacts/task_c/README.md)
