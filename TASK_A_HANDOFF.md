# Bàn giao Task A · KConf theo từng checkpoint

## Kết quả đã xác nhận

Ngưỡng đang dùng là `KConf_old > 0.6`, tức ít nhất **7/10** lượt xác nhận giá trị cũ trên checkpoint gốc. Llama và Qwen có hai danh sách riêng. WikiBigEdit chỉ nhận ca sửa dữ kiện sai trong cùng phạm vi thời gian.

| Model | Đã đo trên split full | Đạt ngưỡng | Còn thiếu so với 300 |
|---|---:|---:|---:|
| Llama 3 8B Instruct | 246 | **82** (79 CounterFact, 3 UnKEBench) | 218 |
| Qwen2.5 7B Instruct | 246 | **53** (51 CounterFact, 2 UnKEBench) | 247 |

33 fact full từ lượt trước đã được lọc lại. Hai lô mới thêm **213 fact**, tương ứng **4.260 lượt sinh** trên hai checkpoint. Tổng cộng có **4.920 lượt full** và **260 lượt dev**. Lô kế tiếp có **48 fact đã duyệt và khóa manifest, chưa đo**, gồm 43 UnKEBench và 5 WikiBigEdit.

- [Danh sách Llama](artifacts/task_a/facts_locked_llama.jsonl), [danh sách Qwen](artifacts/task_a/facts_locked_qwen.jsonl) và [số đếm](artifacts/task_a/summary.json).
- [Archive run có thể phục hồi](artifacts/task_a/runs.tar.gz) và [SHA-256](artifacts/task_a/runs.tar.gz.sha256). Archive gồm 5 thư mục run với manifest, raw shards, nhãn, kết quả khóa và manifest của lô 48.
- [Báo cáo lô đầu](data/task_a/RESULTS.md) và [cách chuẩn hóa nguồn](data/task_a/README.md). Config và quyết định duyệt probe được giữ trong `configs/p1/` và `data/task_a/`.

Việc chấm lô mở rộng dùng quy tắc cho câu trả lời ngắn, có đối soát thủ công câu sát ngưỡng và câu mơ hồ. Các nhãn mơ hồ chưa phân giải loại fact đó khỏi danh sách của checkpoint tương ứng. Các run đã xong giữ cả raw text, token IDs, seed và bằng chứng theo từng lượt.

## Khôi phục ở phiên mới

Chạy các lệnh từ thư mục gốc repo. Có thể chạy lô 48 trực tiếp từ manifest trong archive.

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

## Chạy lô 48 fact đã duyệt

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

Dự kiến **480 lượt/model**, tổng 960 lượt. Nếu bị gián đoạn, chạy lại đúng lệnh trên để tiếp tục từ shard đã ghi. Giữ nguyên batch size, manifest và checkpoint. Model revision, seed, EOS, temperature 0,7, top-p 0,7, giới hạn 48 token và bộ sinh ngẫu nhiên riêng từng draw được ghi trong manifest của run.

Rà các dòng `ambiguous` và các fact sát ngưỡng. Nếu sửa nhãn, ghi JSONL với `key` là cặp `[fact_id, evidence]` từ nhãn gốc, kèm `label` và `reason`. Chạy lại judge với `--overrides <tệp>`. Sau đó khóa riêng từng model.

```bash
run=runs/task_a_expand_003
for model in llama qwen; do
  python -m scripts.task_a lock --model "$model" --threshold 0.6 --finalize \
    --manifest "$run/candidates.jsonl" --output "$run" --labels "$run/labels.jsonl"
done
```

Hai đầu ra mới là `facts_locked_llama_gt0.6.jsonl` và `facts_locked_qwen_gt0.6.jsonl` trong run 003. Khi tổng hợp, gộp theo từng model với danh sách trong `artifacts/task_a/`, kiểm tra đầu ra duy nhất theo `fact_id` và nhóm thực thể–quan hệ, rồi áp dụng mục tiêu 100 fact mỗi nguồn và điền phần thiếu từ các fact đạt còn lại theo `stable_order` trong `scripts/task_a.py`, tối đa 300 fact/model.

Để tiếp tục mở rộng đến 300, tạo manifest mới từ các fact đã xác minh hai target và đã duyệt đúng phiên bản probe. Pool hiện còn thiếu chủ yếu vì số ứng viên đạt trên Qwen thấp và các nguồn ngoài CounterFact có ít ca vượt ngưỡng. Những ca chờ bằng chứng và probe bị loại nằm trong danh sách lý do đã lưu.
