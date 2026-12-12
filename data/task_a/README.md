# Task A · Tuyển fact và KConf

WikiBigEdit chỉ nhận các ca sửa một giá trị sai trong cùng phạm vi. Bản ghi cũ chứng minh giá trị sai từng xuất hiện trong snapshot. Nguồn độc lập xác nhận giá trị sửa. Các ca thay người giữ chức vụ từ pilot nằm ngoài core.

`probe_reviews.jsonl` lưu quyết định rà probe độc lập theo cặp `fact_id` và nguyên văn câu hỏi. Quyết định `revise` chỉ cho phép chạy sau khi phiên bản sửa có dòng `pass` riêng. Hai target nằm trong dữ liệu chấm. Payload model chỉ chứa câu hỏi và yêu cầu trả lời ngắn.

## Tái tạo đầu vào

Dùng bản CounterFact gốc của ROME có SHA-256 được pin trong `scripts/counterfact.py`, bản `final_data_v3.json` đã pin trong `scripts/unke_candidates.py` và bốn snapshot được pin trong `scripts/task_a_wikibigedit.py`. Lưu ở các tên dưới đây trước khi chạy. `data/raw/`, `data/processed/` và `runs/` được Git bỏ qua.

```bash
python -m scripts.task_a_counterfact data/raw/task_a/counterfact.json configs/p1/counterfact_task_a_candidates.json data/processed/task_a
python -m scripts.unke_candidates data/raw/task_a/unke_final_data_v3.json configs/p1/unke_evidence.json data/processed/task_a
python -m scripts.task_a_wikibigedit data/raw/task_a/wiki runs/counterfact_alphaedit_pilot_001/wikibigedit_cross_snapshot.json configs/p1/wikibigedit_task_a_candidates.json data/processed/task_a

python -m scripts.task_a freeze \
  --candidates data/processed/task_a/{counterfact,unke,wikibigedit}_candidates.jsonl \
  --reviews data/task_a/probe_reviews.jsonl \
  --output runs/task_a_pool_002
```

## Probe và khóa kết quả

Chạy lần lượt từng model với `--split dev` trên manifest dev. Sau smoke, dùng manifest pool và `--split full` cho lượt tuyển. Các lượt đo GPU dùng PyTorch 2.6.0+cu124, Transformers 4.51.3 và Accelerate 1.6.0. Trên một RTX 3090, nạp lần lượt hai checkpoint BF16. Revision, native chat template, seed và cấu hình sampling được ghi trong manifest của mỗi checkpoint.

```bash
python -m scripts.task_a probe --model llama --split full \
  --manifest runs/task_a_pool_002/candidates.jsonl --output runs/task_a_pool_002 --cache /tmp/p1-task-a-models
python -m scripts.task_a probe --model qwen --split full \
  --manifest runs/task_a_pool_002/candidates.jsonl --output runs/task_a_pool_002 --cache /tmp/p1-task-a-models
```

Chạy lại cùng lệnh để tiếp tục. Lượt đã ghi chỉ được bỏ qua khi khóa và hash manifest khớp. Mỗi dòng nhãn có `key`, `completion_hash` (hàm `digest` của shard gốc), `label` và `evidence`. Một lượt sai hoặc lạc đề vẫn được tính trong mẫu số 10. Nhãn mơ hồ được giữ lại để đối soát. Fact thiếu 10 nhãn phân giải trên checkpoint nào bị loại khỏi danh sách của checkpoint đó.

```bash
for model in llama qwen; do
  python -m scripts.task_a lock --model "$model" --threshold 0.6 \
    --manifest runs/task_a_pool_002/candidates.jsonl --output runs/task_a_pool_002 \
    --labels runs/task_a_pool_002/labels.jsonl --finalize
done
```

`--finalize` khóa kết quả của pool được chỉ định sau khi đã chấm các lượt full. Danh sách của mỗi checkpoint lấy các fact có ít nhất 7/10 lượt xác nhận `o_old` (`KConf_old > 0.6`). Kết quả có hậu tố `_<model>_gt0.6` cho từng tệp `probe`, `kconf_summary`, `kconf_rejected` và `facts_locked`. Mỗi checkpoint có mục tiêu 240 fact, với tối đa 80 fact từ mỗi dataset. Việc khóa kết quả theo pool chưa thay cho phê duyệt G0.
