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

```bash
unset VIRTUAL_ENV            # môi trường dev của Zulip bật sẵn virtualenv riêng
uv run python -m nosa_agent migrate
uv run python -m nosa_agent run
```

Khi Agent tắt một lúc, hàng đợi sự kiện của Zulip hết hạn; lúc chạy lại, Agent
đăng ký hàng đợi mới và xử lý bù các tin nhắn đã bỏ lỡ.

## Test và lint

```bash
scripts/test   # tạo DB nosa_agent_test nếu chưa có, rồi chạy pytest
scripts/lint   # ruff, mypy --strict, shellcheck
```

`./tools/lint` và `./tools/run-mypy` của Zulip bỏ qua thư mục này.
