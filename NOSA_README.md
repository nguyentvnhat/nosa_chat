# nosa_chat: ghi chú kiến trúc và bảo mật

Đây là tài liệu nội bộ để làm quen nhanh với codebase. `nosa_chat` là bản fork
**nguyên vẹn** của [Zulip](https://github.com/zulip/zulip) (`14.0-dev`), tính
đến commit `49f2262701` (ngày 2026-12-03). README gốc của Zulip vẫn nằm ở
`README.md`; tài liệu này được tách riêng để không bị conflict khi merge từ
upstream.

Tài liệu chính thức chi tiết hơn nằm trong `docs/` (khoảng 185.000 từ). Nên đọc
trước: `docs/overview/architecture-overview.md`,
`docs/subsystems/directory-structure.md`, `docs/subsystems/events-system.md`.

---

## 1. Tổng quan stack

| Lớp | Công nghệ |
|---|---|
| Backend chính | Python 3, Django 5.2 (WSGI, chạy bằng uWSGI ở production) |
| Realtime | Tornado (long-polling `/json/events`, websocket-free) |
| Hàng đợi / worker | RabbitMQ + các queue worker trong `zerver/worker/` |
| Cơ sở dữ liệu | PostgreSQL (full-text search bằng `pgroonga` tuỳ chọn) |
| Cache | Memcached; Redis dùng cho rate limit |
| Frontend | TypeScript/JS (`web/src`), Handlebars templates, webpack |
| Trang help | Astro Starlight (`starlight_help/`) |
| Triển khai | Puppet (`puppet/`), nginx, supervisord |
| Quản lý gói | `uv` (Python, `uv.lock`), `pnpm` (JS, `pnpm-lock.yaml`) |

## 2. Luồng request

```
Trình duyệt / app mobile / bot API
            │
          nginx ──────────────► Tornado (/json/events, /api/v1/events)
            │                       ▲  giữ event queue theo từng client
            ▼                       │
   Django (uWSGI) ── send_event ──► RabbitMQ / notify Tornado
            │                       │
     PostgreSQL, memcached          ▼
                              Queue workers (email, push, thumbnail,
                              outgoing webhooks, embed link, ...)
```

Một thao tác ghi điển hình (ví dụ gửi tin nhắn):

1. URL trong `zproject/urls.py` trỏ tới view trong `zerver/views/`.
2. View kiểm tra quyền, parse tham số bằng `typed_endpoint` (pydantic), rồi gọi
   hàm `do_*` trong `zerver/actions/`.
3. Hàm `do_*` ghi DB trong transaction và gọi `send_event_on_commit`.
4. Tornado (`zerver/tornado/event_queue.py`) đẩy event tới các client đang
   long-poll; client cập nhật state trong `web/src/server_events_dispatch.js`.
5. Việc chậm (email, push notification) được đẩy vào queue và xử lý ở
   `zerver/worker/`.

**Quy tắc vàng:** mọi thay đổi dữ liệu đi qua `zerver/actions/`, không ghi model
trực tiếp từ view. Như vậy event, audit log (`RealmAuditLog`) và cache luôn
được cập nhật đúng.

## 3. Bản đồ thư mục

| Thư mục | Vai trò |
|---|---|
| `zproject/` | Cấu hình Django: `settings.py`, `computed_settings.py`, `default_settings.py`, `urls.py`, auth backends (`backends.py`) |
| `zerver/models/` | Django models (Realm, UserProfile, Message, Stream, Subscription, ...) |
| `zerver/actions/` | Logic nghiệp vụ có side effect (`do_send_messages`, `do_create_user`, ...) |
| `zerver/views/` | HTTP endpoint (REST API + trang web) |
| `zerver/lib/` | Thư viện dùng chung: markdown, cache, upload, narrow/search, permission check |
| `zerver/tornado/` | Server realtime và event queue |
| `zerver/worker/` | Các queue consumer |
| `zerver/webhooks/` | Hơn 100 integration nhận webhook (GitHub, Jira, ...) |
| `zerver/openapi/zulip.yaml` | Đặc tả REST API, được dùng để validate response trong test |
| `zerver/migrations/` | Migration DB |
| `zerver/tests/` | Test backend |
| `web/src/` | Frontend, khoảng 400 module TS/JS |
| `web/templates/` | Template Handlebars phía client |
| `web/styles/` | CSS |
| `web/tests/` | Test frontend chạy trên Node |
| `templates/` | Template Jinja2 phía server (trang login, email, ...) |
| `analytics/` | Thống kê, biểu đồ hoạt động |
| `corporate/` | Billing / plan (chỉ dùng cho bản Cloud) |
| `zilencer/` | Push notification bouncer (dành cho server trung tâm) |
| `confirmation/` | Link xác nhận (đăng ký, đổi email) |
| `puppet/`, `scripts/` | Cài đặt và vận hành production |
| `tools/` | Công cụ dev: lint, test, provision, run-dev |
| `starlight_help/`, `api_docs/` | Help center và tài liệu API |

## 4. Công thức để làm việc nhanh

### Môi trường dev trên Mac Intel macOS 13 (không có Docker Desktop)

Dùng Colima thay Docker Desktop, cùng Vagrant:

```bash
colima start                       # mỗi lần khởi động lại máy
vagrant up --provider=docker       # khởi động container dev
vagrant ssh                        # vào container, repo ở ~/zulip
```

Hai điểm đã xử lý khi dựng lần đầu:

- `~/.docker/config.json` không được có `"credsStore": "desktop"`.
- pnpm không hardlink được qua ổ chia sẻ virtiofs. Trong container đã đặt
  `pnpm config set --location=global package-import-method copy`. Nếu tạo lại
  container thì phải đặt lại trước khi chạy `./tools/provision`.

### Chạy và kiểm tra (bên trong `vagrant ssh`)

```bash
./tools/provision          # cài / cập nhật dependency
./tools/run-dev            # http://localhost:9991
./tools/lint path/to/file  # lint + mypy + tsc
./tools/test-backend zerver.tests.test_messages
./tools/test-js-with-node
```

### Thêm một API endpoint mới

1. Viết view trong `zerver/views/<area>.py` dùng `@typed_endpoint`.
2. Đăng ký route trong `zproject/urls.py` bằng `rest_path(...)`.
3. Logic ghi DB đặt trong `zerver/actions/<area>.py`, phát event bằng
   `send_event_on_commit`.
4. Khai báo endpoint trong `zerver/openapi/zulip.yaml` và tăng
   `API_FEATURE_LEVEL` trong `version.py`, ghi changelog ở `api_docs/changelog.md`.
5. Nếu có event mới: thêm schema vào `zerver/lib/event_types.py`, xử lý ở
   `zerver/lib/events.py` (`apply_event`) và test trong
   `zerver/tests/test_events.py`.
6. Viết test trong `zerver/tests/`.

### Thêm cột hoặc model mới

1. Sửa model trong `zerver/models/`.
2. `./manage.py makemigrations` rồi đọc lại migration
   (xem `docs/subsystems/schema-migrations.md`).
3. Nếu là realm/user setting, xem `docs/subsystems/settings.md`.

### Sửa giao diện

1. Tìm module trong `web/src/` (tên file thường trùng tên tính năng, ví dụ
   `compose.js`, `message_list.ts`, `settings_org.ts`).
2. Template nằm ở `web/templates/`, CSS ở `web/styles/`.
3. Dữ liệu ban đầu của client lấy từ `/register` (`zerver/lib/events.py`
   `fetch_initial_state_data`), sau đó cập nhật bằng event.

### Thêm integration webhook

Sao chép một thư mục mẫu trong `zerver/webhooks/` (ví dụ `helloworld`) và làm
theo `docs/webhooks/incoming-webhooks-walkthrough.md`.

### Tuỳ biến cấu hình

Không sửa `zproject/default_settings.py` cho production; dùng
`/etc/zulip/settings.py` (mẫu ở `zproject/prod_settings_template.py`) và
`/etc/zulip/zulip-secrets.conf`.

### Giữ fork cập nhật

```bash
git remote add upstream https://github.com/zulip/zulip.git
git fetch upstream && git rebase upstream/main
```

Nên đặt tuỳ biến riêng của nosa_chat vào file/module mới hoặc qua settings thay
vì sửa trực tiếp file lõi, để rebase ít conflict.

---

## 5. Kết quả quét bảo mật (2026-12-04)

### 5.1. Malware / code bị chèn: **không phát hiện**

- `HEAD` (`49f2262701`) nằm nguyên trong lịch sử chính thức của
  `github.com/zulip/zulip` (`git merge-base --is-ancestor`). Vì hash commit
  bao trùm toàn bộ nội dung cây file, mã nguồn đã commit giống hệt bản gốc.
- Working tree sạch: không có file sửa, file untracked hay file bị ignore lạ.
- Không có git hook đang hoạt động trong `.git/hooks` và không có cấu hình git
  local đáng ngờ (`core.hooksPath`, `filter`, `fsmonitor`, ...).
- Chưa có `node_modules` hay virtualenv nào được cài trong thư mục này, nên
  chưa có gói bên thứ ba nào chạy trên máy.

Lưu ý: điều này chứng minh code giống upstream, không chứng minh upstream không
có lỗi. Zulip có CodeQL và zizmor trong `.github/workflows/`.

### 5.2. Lỗ hổng dependency đã biết

Quét bằng `pip-audit` (theo `uv.lock`) và `pnpm audit` (theo `pnpm-lock.yaml`).

**Python, ảnh hưởng runtime production (nên ưu tiên):**

| Gói | Bản hiện tại | Ghi chú |
|---|---|---|
| `tornado` | 6.5.10 | 4 CVE, sửa ở 6.6 / 6.6.1. Đây là server realtime, phơi ra Internet |
| `social-auth-core` | 4.9.1 | 7 advisory, sửa ở 5.0.x / 6.2.0. Liên quan đăng nhập OAuth/SAML |
| `oauthlib`, `pyasn1`, `dnspython`, `opentelemetry-api` | | mỗi gói 1 đến 4 advisory |

**Python, chủ yếu dev/test:** `filelock` (17), `twisted` (8), `soupsieve` (3),
`wcmatch` (1).

**JavaScript:** 37 advisory (2 critical, 21 high). Tất cả critical/high nằm
trong **công cụ build** chứ không nằm trong bundle gửi tới trình duyệt:

- `tar` (qua `webfonts-loader > ... > node-gyp`): path traversal / DoS khi giải
  nén archive độc hại.
- `cross-spawn` (qua `webpack-cli`): command injection, chỉ trên Windows.
- `astro` (help center): XSS mức low.

### 5.3. Đã vá (nhánh `security-dependency-bumps`, 2026-12-04)

| Gói | Cũ → Mới |
|---|---|
| `tornado` | 6.5.10 → 6.6.2 (chỉ trên Python ≥ 3.11) |
| `twisted` | 26.4.0 → 26.10.0 |
| `oauthlib` | 4.0.0 → 4.0.1 |
| `pyasn1` | 0.6.4 → 0.6.5 |
| `opentelemetry-api` | 1.45.1 → 1.45.3 |

Chưa vá, có lý do:

- `tornado` trên Python 3.10 và `soupsieve`: bản vá cần Python ≥ 3.11. Vì vậy
  **staging/prod dùng Ubuntu 24.04** (Python 3.12).
- `social-auth-core`: team đăng nhập bằng email/mật khẩu (Gmail cá nhân), không
  dùng SSO. Trên prod chỉ bật `EmailAuthBackend`, nên lỗi này không có đường khai
  thác.
- `filelock`, `wcmatch`: chỉ dùng trong công cụ dev.

Test: 1116/1118 test backend liên quan pass. 2 test
`RealmPropertyActionTest` lỗi cả trên lockfile gốc, nên không do bản vá.

### 5.4. Khuyến nghị

1. **Không tự nâng version riêng lẻ trong fork.** Zulip cập nhật dependency
   thường xuyên; cách an toàn nhất là rebase lên `upstream/main` định kỳ rồi
   chạy `./tools/provision`. Chỉ tự bump (sửa `pyproject.toml` rồi `uv lock`)
   khi cần vá gấp, đặc biệt với `tornado` và `social-auth-core`.
2. Theo dõi
   [security advisories của Zulip](https://github.com/zulip/zulip/security/advisories)
   và đọc `SECURITY.md`.
3. Chạy lại quét trước mỗi lần deploy:

   ```bash
   uv export --frozen --no-hashes --all-groups -o /tmp/req.txt
   uvx pip-audit -r /tmp/req.txt --no-deps --disable-pip
   pnpm audit --prod
   ```

4. Khi deploy production, dùng installer chính thức (`scripts/setup/install`)
   và giữ bí mật `/etc/zulip/zulip-secrets.conf`; không commit secret vào repo.
