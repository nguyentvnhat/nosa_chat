# Nhật ký VPS

`tools/nosa/vps.sh` tự thêm một dòng vào bảng này sau mỗi lần cập nhật
(`release`), quay lại bản cũ (`rollback`) hoặc khởi động lại (`restart`).
Dòng cuối của mỗi VPS là phiên bản đang chạy. Commit file này sau mỗi lần
thao tác.

Danh sách VPS nằm trong `tools/nosa/vps.tsv`. Thêm VPS mới: cài bằng
`tools/nosa/install-new.sh`, rồi thêm một dòng vào file đó.

| Thời gian | VPS | Thao tác | Image | Người làm |
|---|---|---|---|---|
| 2026-12-05 | uway | install | ghcr.io/nguyentvnhat/nosa-chat:1caf677 | nhatnguyen |
| 2026-12-19 09:23 | trivo | install | ghcr.io/nguyentvnhat/nosa-chat:604ce9d | nhatnguyen |
