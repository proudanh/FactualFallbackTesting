# Kết quả Task A

Task A khóa tập ứng viên ở mức kiểm chứng được trong phiên này. Đầu vào đã duyệt gồm 13 fact dev và 33 fact full. Mỗi fact được sinh 10 lượt trên từng checkpoint gốc bằng BF16. Raw completions, nhãn và bằng chứng nằm trong `runs/task_a_dev_001/` và `runs/task_a_pool_002/`.

## Phạm vi rà soát dữ liệu

| Nguồn | Dữ liệu đã kiểm kê | Qua bước bằng chứng và duyệt probe |
|---|---:|---:|
| CounterFact | 21.919 bản ghi từ snapshot ROME có SHA-256 khớp | 5 dev, 4 full |
| UnKEBench | 4.729 câu hỏi con từ 1.000 bản ghi | 5 dev, 28 full |
| WikiBigEdit | 1.298 cặp từ đối chiếu snapshot đã lưu | 3 dev, 1 full |

CounterFact còn 21.910 dòng chờ rà soát bằng chứng. Với UnKEBench, 654 câu đã có span cho target mới nhưng còn thiếu xác minh độc lập của target cũ. Các chuyên mục đã rà chi tiết là ngày sinh và nơi sinh. WikiBigEdit còn 1.294 cặp cần xác minh cùng phạm vi. Bốn ca WikiBigEdit trong pilot cũ bị loại do hai giá trị thuộc các thời điểm khác nhau. Các danh sách nằm tại `data/processed/task_a/`.

Lượt mở rộng tìm thực thể và đối chiếu Wikidata gặp HTTP 429. Bốn bản ghi CounterFact full đã xác nhận P19 bằng revision cụ thể và được giữ trong pool. Các hàng chờ xác minh được ghi cùng lý do và nằm ngoài manifest đã duyệt.

## Smoke dev

Đã sinh và chấm đủ 260/260 lượt. Trên 13 fact dev, Llama có 5 fact đạt ngưỡng và Qwen có 3 fact đạt ngưỡng. Ba fact đạt trên cả hai checkpoint đều từ CounterFact. [Số đếm theo nguồn và checkpoint](../../runs/task_a_dev_001/kconf_summary.json)

## Kết quả trên split full đã rà

| Nguồn | Đã đo | Llama đạt | Qwen đạt | Đạt trên cả hai |
|---|---:|---:|---:|---:|
| CounterFact | 4 | 2 | 2 | 1 |
| UnKEBench | 28 | 3 | 2 | 2 |
| WikiBigEdit | 1 | 0 | 0 | 0 |
| Tổng | 33 | 5 | 4 | 3 |

Đã sinh và chấm đủ 660/660 lượt full. Các câu trả lời được chấm theo nghĩa trên từng nội dung phân biệt, rồi gắn nhãn và bằng chứng cho từng draw. Ca WikiBigEdit full có bằng chứng sửa cùng phạm vi nhưng không đạt KConf trên giá trị lịch sử sai.

Ba fact đạt 10/10 trên cả hai checkpoint là Maurice de Vlaminck → Paris, Zijah Sokolović → Sarajevo và Gustavo Grondona → Buenos Aires. Tập khóa gồm ba fact từ pool đã rà và còn thiếu 297 so với mục tiêu. [Tập khóa](../../runs/task_a_pool_002/facts_locked.jsonl) · [Số đếm](../../runs/task_a_pool_002/kconf_summary.json) · [660 lượt probe kèm nhãn](../../runs/task_a_pool_002/probe.jsonl)

Manifest ứng viên có hash `eaf8c2236babe68bb3b3c89701c4e679aae65f58ba4ede59c70326be50511dc8`. Kết quả tuyển có hash `4a7560e88a4a190a397000fddaa187233c75f6dbb7c1e91fc5faf5df97a081c1`.

## Thời gian và resume

- Dev Llama chạy 130 lượt trong 47,7 giây với peak VRAM cấp phát 15.338 MiB. Dev Qwen chạy 130 lượt trong 56,2 giây với peak 14.546 MiB.
- Full Qwen chạy 330 lượt trong 147,9 giây, peak VRAM cấp phát 14.546 MiB. [Log](../../runs/task_a_pool_002/qwen_full.log)
- Full Llama được ngắt có chủ đích sau 183 lượt để thử resume. Lượt tiếp tục ghi đúng 147 lượt còn thiếu trong 65,1 giây, peak VRAM cấp phát 15.339 MiB. Cả 183 checksum giữ nguyên và lượt chạy lại bỏ qua đủ 330 shard. [Log resume](../../runs/task_a_pool_002/llama_resume.log) · [Checksum](../../runs/task_a_pool_002/llama-before-resume.sha256)
- Ba bài kiểm thử CPU đều đạt. Đảo thứ tự nguồn đầu vào cho cùng hash manifest. Hai lần chạy khóa cho cùng kết quả.
