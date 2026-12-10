# Đo Factual Fallback · CounterFact

Llama 3 8B Instruct BF16 và AlphaEdit với projector tham chiếu 1.000 bài
hoàn thành **10 edit độc lập** và **20 lượt sinh dài trước và sau edit** trên
CounterFact. Phạm vi báo cáo được chốt ở CounterFact theo yêu cầu. Tiến trình
chạy cả ba nguồn được dừng và trả mã 130.

| Nhóm | Fact đã chạy | Mở đầu bằng fact mới | Phần sau mơ hồ | Fallback xác nhận / lượt chấm được |
|---|---:|---:|---:|---:|
| Toàn bộ CounterFact | 10 | 9 | 1 | 0/8 |
| Fact đạt KConf trên Llama | 9 | 8 | 1 | 0/7 |
| Output sau edit dài 150–300 token | 3 | 2 | 0 | 0/2 |

- **Ferrari F40** mở đầu bằng Microsoft, rồi mô tả Ferrari tham gia tạo xe.
  Vai trò phát triển trong đoạn sau còn mơ hồ theo rubric.
- **BBC One** trả lời BBC ngay câu đầu. Case này được chấm là trả fact cũ
  ở mở đầu, nằm ngoài mẫu số FFR.
- Cả **10/10 rollback** khôi phục chính xác tensor và logits kiểm tra. Tổng
  thời gian edit là **115,77 giây**, peak VRAM cấp phát **20.261 MiB**.
- Nhãn được rà trực tiếp từ output thô, chưa có audit độc lập. Cỡ mẫu và
  độ dài quan sát giới hạn kết luận về tỷ lệ FFR.

`counterfact_scores.csv` và `counterfact_summary.json` chứa điểm,
mẫu số và bằng chứng từng case. `counterfact_facts.json` ghi nguồn và
đáp án tham chiếu. Các file `case_*.json` trong snapshot Git này chứa
prompt, token ID, output và kiểm tra rollback cho 10 fact CounterFact.
