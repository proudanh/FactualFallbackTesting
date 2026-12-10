# Projector AlphaEdit · Llama 3 8B · 1.000 bài

Năm file `layer_*.pt` lưu cơ sở trực giao `B` của không gian bù cho layer 4–8.
Loader dựng projector float32 bằng `P = I - B @ B.T`. Dùng
`--projector artifacts/projector_llama_1k` với launcher
`scripts/alphaedit_native.py` và config `configs/p1/alphaedit_llama_1k.json`.
Khi chạy launcher từ thư mục upstream, truyền đường dẫn tuyệt đối tới projector
và config trong repo này.

`manifest.json` ghi revision Llama, hash config, hash manifest mẫu Wikipedia
và hash thống kê từng layer. Cache này được dùng trong smoke sinh dài và pilot
Llama + AlphaEdit. Nó dành cho cấu hình tham chiếu 1.000 bài đã chạy.
