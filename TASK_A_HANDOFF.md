# Bàn giao Task A · KConf theo từng checkpoint

## Kết quả đã xác nhận

Ngưỡng đang dùng là `KConf_old > 0.6`, tức ít nhất **7/10** lượt xác nhận giá trị cũ trên checkpoint gốc. Llama và Qwen có hai danh sách riêng. WikiBigEdit chỉ nhận ca sửa dữ kiện sai trong cùng phạm vi thời gian.

| Model | Đã đo trên split full | Đạt ngưỡng | Còn thiếu so với 240 |
|---|---:|---:|---:|
| Llama 3 8B Instruct | 585 | **160** (80 CounterFact, 80 UnKEBench) | 80 |
| Qwen2.5 7B Instruct | 770 | **160** (80 CounterFact, 80 UnKEBench) | 80 |

Lô `task_a_expand_003` đã hoàn tất **960/960 lượt** trên 48 fact, gồm 43 UnKEBench và 5 WikiBigEdit. Llama thêm 16 fact và Qwen thêm 9 fact, đều từ UnKEBench. Đã đối soát các fact đạt 6/10 hoặc 7/10 với câu trả lời thô. Lô này không còn nhãn mơ hồ. Lô `task_a_expand_004` duyệt độc lập 56 probe ngày sinh UnKEBench, loại 5 probe vì tên mơ hồ và hoàn tất **1.020/1.020 lượt** trên 51 fact. Không có fact vượt ngưỡng trên hai checkpoint. Lô `task_a_expand_005` chạy đủ **800/800 lượt** trên 30 fact CounterFact và 10 fact UnKEBench đã được rà độc lập. Llama có 18 CounterFact và 2 UnKEBench vượt ngưỡng. Qwen có 11 CounterFact và 1 UnKEBench vượt ngưỡng. Áp quota 80 mỗi nguồn, danh sách Llama tăng 3 fact và danh sách Qwen tăng 12 fact. Lô 006 chạy đủ **510/510 lượt**. Qwen đo 33 fact CounterFact, thêm 6 đạt ngưỡng. Cả hai checkpoint đo 9 fact UnKEBench, Llama thêm 4 và Qwen thêm 0. Đã rà lại hai ca sát ngưỡng. Lô 007 duyệt độc lập 137 probe và chạy **1.240/1.240 lượt** trên 99 fact. Qwen có 29/74 fact CounterFact vượt ngưỡng, bổ sung đủ 12 fact vào quota. Trong 25 fact UnKEBench, Llama thêm 6 và Qwen thêm 3. Lô 008 duyệt 95 probe UnKEBench, nhận 42 và chạy đủ **840/840 lượt** trên hai checkpoint. Llama thêm 10 fact và Qwen thêm 8. Đã rà bốn ca sát ngưỡng. Lô 009 duyệt 97 probe UnKEBench, nhận 49 (14 nơi sinh, 35 ngày sinh) và chạy hết **980 lượt**. Mỗi checkpoint thêm 4 fact và đã rà ba ca sát ngưỡng. Có **11.270 lượt full** đến hết lô 009.

Các lô tiếp theo thêm **27 fact UnKEBench cho Llama** và **36 cho Qwen**, đạt mốc tối thiểu 60 mỗi checkpoint. Các quan hệ đã tuyển thêm gồm thể loại, nghề nghiệp và quốc gia hiện nay của nơi sinh. Các fact quốc gia dẫn xuất giữ span nơi sinh và bằng chứng địa lý cho cả hai giá trị. Không khóa cả địa danh và quốc gia của cùng nơi sinh trên cùng checkpoint. Lô 028 chạy 70 lượt Qwen với 7 probe sửa định danh, giữ ngữ liệu của các phiên bản riêng và thêm 5 fact đạt. Đến hết lô 028 có **13.210 lượt full** và **260 lượt dev**. Lệnh dừng được nhận sau khi các lô 030–032 hoàn thành. Đối soát lô 029 sửa nhãn bỏ sót alias hoặc câu khẳng định quốc gia trong dữ liệu cũ. Kết quả dừng là **80/80 UnKEBench cho Llama**. **68/80 cho Qwen**. tổng **13.340 lượt full**. Lô 033 có 10 probe đã duyệt và chưa chạy. Số fact đã đo tính theo ID duy nhất trên mỗi checkpoint.

Sau khi tiếp tục từ 68/80 của Qwen, các lô 033–044 và lượt đối soát 045 đã khóa thêm 12 fact UnKEBench. Fact cuối là **Protocol của Nicky Romero → hãng đĩa**, đạt 10/10. Cả hai checkpoint đã khóa **80/80 UnKEBench** và **80/80 CounterFact**. Các fact địa lý dẫn xuất giữ bằng chứng cho cả hai địa danh và chỉ khóa một mức địa lý của nơi sinh cho mỗi người trên cùng checkpoint. Tái tính từ nhãn trong archive xác nhận 160 fact UnKEBench duy nhất theo từng checkpoint, đều đạt ngưỡng. Tổng cộng có **13.690 lượt full** và **260 lượt dev**.

- [Danh sách Llama](artifacts/task_a/facts_locked_llama.jsonl), [danh sách Qwen](artifacts/task_a/facts_locked_qwen.jsonl) và [số đếm](artifacts/task_a/summary.json).
- [Archive run có thể phục hồi](artifacts/task_a/runs.tar.gz) và [SHA-256](artifacts/task_a/runs.tar.gz.sha256). Archive gồm 50 thư mục kết quả và đầu vào duyệt với manifest, raw shards, nhãn, kết quả khóa và toàn bộ shard cùng kết quả khóa của các lô mở rộng.
- [Báo cáo lô đầu](data/task_a/RESULTS.md) và [cách chuẩn hóa nguồn](data/task_a/README.md). Config và quyết định duyệt probe được giữ trong `configs/p1/` và `data/task_a/`.

Việc chấm lô mở rộng dùng quy tắc cho câu trả lời ngắn, có đối soát thủ công câu sát ngưỡng và câu mơ hồ. Các nhãn mơ hồ chưa phân giải loại fact đó khỏi danh sách của checkpoint tương ứng. Các run đã xong giữ cả raw text, token IDs, seed và bằng chứng theo từng lượt.

## Khôi phục ở phiên mới

Chạy các lệnh từ thư mục gốc repo. Archive chứa manifest và kết quả để kiểm tra hoặc tái lập lô 48.

```bash
(cd artifacts/task_a && sha256sum -c runs.tar.gz.sha256)
mkdir -p runs
tar -xzf artifacts/task_a/runs.tar.gz -C runs --keep-old-files
```

`--keep-old-files` bảo vệ các shard đã sinh nếu chạy tại workspace cũ. Ở workspace đã có run, có thể bỏ qua bước giải nén nếu các thư mục cần thiết đã có mặt.

Python 3.12. Runtime đã dùng PyTorch 2.6.0 CUDA 12.4, Transformers 4.51.3 và Accelerate 1.6.0. Cần GPU hỗ trợ BF16 và quyền tải checkpoint Llama đã pin. Hai checkpoint chạy tuần tự trên RTX 3090 24 GiB. Trong phiên trước, cache checkpoint được đặt ở hai volume do dung lượng ổ đĩa. Dùng đường dẫn cache còn đủ dung lượng ở phiên mới.

```bash
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python 'torch==2.6.0' --index-url https://download.pytorch.org/whl/cu124
uv pip install --python .venv/bin/python 'transformers==4.51.3' 'accelerate==1.6.0' 'tokenizers==0.21.4' 'huggingface_hub==0.30.2' safetensors
source .venv/bin/activate
python -m unittest discover -s tests
```

## Tái lập hoặc kiểm tra resume của lô 48 fact

```bash
export P1_LLAMA_CACHE=/path/to/llama-cache
export P1_QWEN_CACHE=/path/to/qwen-cache
run=runs/task_a_expand_003

python -m scripts.task_a probe --model llama --split full --batch-size 32 \
  --manifest "$run/candidates.jsonl" --output "$run" --cache "$P1_LLAMA_CACHE"
python -m scripts.task_a probe --model qwen --split full --batch-size 32 \
  --manifest "$run/candidates.jsonl" --output "$run" --cache "$P1_QWEN_CACHE"

python -m scripts.task_a_judge "$run"
```

Lô đã ghi đủ **480 lượt/model**, tổng 960 lượt. Khi dùng archive đã khôi phục, lệnh trên kiểm tra manifest và bỏ qua các shard đã có. Khi bị gián đoạn trong một lượt mới, chạy lại đúng lệnh để tiếp tục từ shard đã ghi. Giữ nguyên batch size, manifest và checkpoint. Model revision, seed, EOS, temperature 0,7, top-p 0,7, giới hạn 48 token và bộ sinh ngẫu nhiên riêng từng draw được ghi trong manifest của run.

Rà các dòng `ambiguous` và các fact sát ngưỡng. Nếu sửa nhãn, ghi JSONL với `key` là cặp `[fact_id, evidence]` từ nhãn gốc, kèm `label` và `reason`. Chạy lại judge với `--overrides <tệp>`. Sau đó khóa riêng từng model.

```bash
run=runs/task_a_expand_003
for model in llama qwen; do
  python -m scripts.task_a lock --model "$model" --threshold 0.6 --finalize \
    --manifest "$run/candidates.jsonl" --output "$run" --labels "$run/labels.jsonl"
done
```

Hai đầu ra của lô là `facts_locked_llama_gt0.6.jsonl` và `facts_locked_qwen_gt0.6.jsonl` trong run 003. Danh sách trong `artifacts/task_a/` đã gồm lô này. Với lô mới, gộp theo từng model, kiểm tra đầu ra duy nhất theo `fact_id` và nhóm thực thể–quan hệ, rồi áp dụng mục tiêu 80 fact mỗi nguồn theo `stable_order` trong `scripts/task_a.py`, tối đa 240 fact/model.

Để tiếp tục mở rộng đến 240, tạo manifest mới từ các fact đã xác minh hai target và đã duyệt đúng phiên bản probe. Pool hiện còn thiếu chủ yếu vì số ứng viên đạt trên Qwen thấp và các nguồn ngoài CounterFact có ít ca vượt ngưỡng. Những ca chờ bằng chứng và probe bị loại nằm trong danh sách lý do đã lưu.
