# nosa_agent

Service riêng của Uway Chat: quản lý công việc và bot "Trợ lý". Không sửa lõi
Zulip (ADR-001), có DB riêng `nosa_agent` (ADR-002), chỉ nói chuyện với Zulip
qua REST và Event API (ADR-003). Kế hoạch và quy tắc: `NOSA_PLAN.md` ở thư mục
gốc.

Mọi lệnh dưới đây chạy trong môi trường dev (`vagrant ssh`, thư mục
`~/zulip/nosa_agent`).

## Tạo bot "Trợ lý"

Bot là generic bot của Zulip. Tạo một lần cho mỗi tổ chức.

**Qua giao diện:** Cài đặt cá nhân → Bot → Thêm bot mới → Loại "Generic", tên
"Trợ lý", tên viết tắt `tro-ly` → Tạo. Bấm nút tải `zuliprc` hoặc sao chép
email và khóa API của bot.

**Qua API** (ví dụ trên dev, bằng tài khoản quản trị `iago`):

```bash
KEY=$(curl -s -X POST http://localhost:9991/api/v1/dev_fetch_api_key \
    -d username=iago@zulip.com | python3 -c 'import json,sys; print(json.load(sys.stdin)["api_key"])')
curl -s -u iago@zulip.com:$KEY http://localhost:9991/api/v1/bots \
    -d "full_name=Trợ lý" -d short_name=tro-ly -d bot_type=1
```

Phản hồi có `user_id` và `api_key`, nhưng không có email; email của bot xem ở
Cài đặt cá nhân → Bot (trên dev là `tro-ly-bot@zulipdev.com`).

**Thêm bot vào kênh:** bot chỉ đọc kênh được mời vào và tin nhắn riêng gửi cho
chính nó (G5). Mời bot vào kênh nào muốn giao việc ở đó.

## Cấu hình

```bash
cp .env.example .env   # rồi điền ZULIP_BOT_EMAIL, ZULIP_BOT_API_KEY, NOSA_AGENT_DB_PASSWORD…
set -a; . ./.env; set +a
scripts/create_db.sh   # tạo DB và user nosa_agent (E0-T05)
```

`.env` không được commit (đã có trong `.gitignore`).

## Chạy

Trong một terminal khác, song song với `./tools/run-dev`:

```bash
scripts/run-dev   # nạp .env, cập nhật DB, chạy API ứng dụng Việc và lắng nghe sự kiện
```

Hoặc từng bước:

```bash
unset VIRTUAL_ENV            # môi trường dev của Zulip bật sẵn virtualenv riêng
set -a; . ./.env; set +a
uv run python -m nosa_agent migrate
uv run python -m nosa_agent run
uv run python -m nosa_agent web   # API ứng dụng Việc, cổng NOSA_VIEC_PORT (mặc định 9999)
```

`./tools/run-dev` chuyển mọi đường dẫn `/viec/` sang cổng 9999, nên API ứng
dụng Việc có ở `http://localhost:9991/viec/api/` và dùng phiên đăng nhập Zulip
của trình duyệt (`docs/nosa/viec-auth.md`). Tài liệu OpenAPI:
`/viec/api/openapi.json` (cần đăng nhập).

Khi Agent tắt một lúc, hàng đợi sự kiện của Zulip hết hạn; lúc chạy lại, Agent
đăng ký hàng đợi mới và xử lý bù các tin nhắn đã bỏ lỡ.

## Dùng bot

Trong kênh có Trợ lý:

- `@Trợ lý giao @người <nội dung> [từ <thời điểm>] [hạn <thời điểm>]
  [hằng ngày|hằng tuần|hằng tháng] [!khẩn|!cao]` tạo việc, đăng thẻ việc vào chủ
  đề `#<mã> <tiêu đề>` và nhắn riêng người nhận. Thời điểm: `hôm nay`, `mai`,
  `thứ 2`…`chủ nhật` (thêm `tuần sau` để chỉ tuần kế tiếp), `dd/mm`, kèm giờ
  như `17h`.
- Việc lặp lại (`hằng tuần`…, hoặc ô "Lặp lại" trong ứng dụng Việc): xong việc
  thì Trợ lý tạo lần kế tiếp, cùng nội dung, hạn dời đến lần lặp kế tiếp chưa qua.
- Thả ✅ vào thẻ việc, hoặc gõ `xong` trong chủ đề việc, để hoàn thành; gỡ ✅
  trong 5 phút để mở lại. Người phụ trách, người giao và điều hành viên trở
  lên mới làm được.

Mỗi sáng từ 8h, Trợ lý đăng tóm tắt ngày hôm trước vào chủ đề "Tóm tắt hằng
ngày" của mỗi nhóm có bảng việc, việc gấp trước: quá hạn, cần làm hôm nay, mới
giao (kèm người phụ trách và hạn), các tin trao đổi đáng chú ý (báo cáo, cần
quyết định, vướng mắc), và việc đã xong. Khi đã bật AI
([Cài đặt AI](../docs/nosa/ai-settings.md)), AI viết câu tóm tắt đầu bản tin và
chọn tin đáng chú ý; lệnh gửi Trợ lý và tin xã giao ("ok", "cảm ơn") bị bỏ qua.

Nhắn riêng cho Trợ lý `việc của tôi` (hoặc `việc của tôi 2` cho trang sau) để
xem việc đang mở của mình.

`@Trợ lý trợ giúp` (hoặc nhắn riêng `giúp`) trả về danh sách lệnh. Tin gửi cho
Trợ lý mà nó không hiểu cũng nhận danh sách này, vì Trợ lý chỉ hiểu các lệnh
trên, chưa hiểu câu nói tự do. Trong tin nhắn riêng nhiều người, Trợ lý chỉ trả
lời khi được @nhắc.

Trợ lý tự vào nhóm khi đăng thẻ việc đầu tiên ở đó (và vào mọi nhóm có bảng khi
khởi động), để đọc được tin `xong`. Nhóm riêng tư thì phải có người mời Trợ lý
vào; khi chưa được mời, Trợ lý vẫn tạo việc và nhắc điều này.

## Thông báo

Người phụ trách và người theo dõi một việc (người giao việc tự động theo dõi)
nhận tin nhắn riêng từ Trợ lý khi việc đổi hạn, đổi cột, đổi người phụ trách
hoặc có bình luận mới. Trợ lý gộp mọi thay đổi trong 5 phút kể từ thay đổi đầu
tiên thành một tin, và không báo cho ai về thay đổi của chính họ. Tiến trình
`run` gửi các tin này.

Mỗi người chọn mức nhận ở ứng dụng Việc → **Thông báo**: việc mình phụ trách
hoặc theo dõi (mặc định), chỉ việc mình phụ trách, hoặc tắt. Tin "giao cho bạn
việc…" luôn được gửi ngay.

## Sao lưu và khôi phục

```bash
set -a; . ./.env; set +a
scripts/backup.sh nosa_agent.dump      # pg_dump dạng custom
scripts/create_db.sh                   # trên máy mới: tạo DB trống
scripts/restore.sh nosa_agent.dump
```

`scripts/test_backup.sh` kiểm tra sao lưu rồi khôi phục cho ra dữ liệu giống
hệt.

## Log

Ở mức `INFO`, log không chứa nội dung tin nhắn, tiêu đề việc hay tên người
(chỉ mã việc và loại sự kiện). Mức `DEBUG` dành cho phát triển.

## Test và lint

```bash
scripts/test              # tạo DB nosa_agent_test nếu chưa có, rồi chạy pytest
scripts/lint              # ruff, mypy --strict, shellcheck
scripts/test_create_db.sh # quyền của user nosa_agent (E0-T05)
scripts/test_backup.sh    # sao lưu và khôi phục (E1-T10)
```

`./tools/lint` và `./tools/run-mypy` của Zulip bỏ qua thư mục này.
