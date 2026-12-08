# nosa_chat: kế hoạch triển khai theo epic

Tài liệu này là **nguồn sự thật duy nhất** cho việc phát triển Nosa Chat. Mọi
phiên làm việc (người hoặc AI agent) đọc file này trước khi bắt đầu, và cập
nhật mục [Nhật ký tiến độ](#10-nhật-ký-tiến-độ) khi kết thúc.

Bản trình bày cho co-founder: https://claude.ai/artifact/LDH6yVTxHvWmCeyepKfFUp
(bản tóm tắt; nếu lệch nhau thì **file này thắng**).

Tài liệu kỹ thuật về codebase gốc: `NOSA_README.md`.

---

## 0. Cách dùng tài liệu này

- Cấu trúc: **Epic** (`E2`) → **Task** (`E2-T05`) → **Test chấp nhận**
  (`AT-E2-12`). Task chỉ được đánh dấu xong khi mọi test chấp nhận đều pass và
  đã ghi bằng chứng (lệnh đã chạy, kết quả) vào nhật ký.
- Trạng thái task: `[ ]` chưa làm, `[~]` đang làm, `[x]` xong, `[!]` bị chặn
  (ghi lý do), `[-]` bỏ (ghi quyết định).
- `🧑` đánh dấu task **cần con người** (quyết định, tài khoản, giấy tờ, thanh
  toán). AI agent dừng ở đây và hỏi, không tự đoán.
- Mọi thay đổi kiến trúc phải được ghi thành một **ADR** trong mục 3 _trước_
  khi code.

---

## 1. Mục tiêu ban đầu (không thay đổi nếu chưa có quyết định của founder)

**Định vị:** Mỗi doanh nghiệp một nền tảng chat riêng, cài tại công ty, có trợ
lý AI và quản lý công việc, dữ liệu không rời khỏi doanh nghiệp.

**Khách mục tiêu:** đơn vị cần lưu dữ liệu nội bộ theo pháp lý (Nghị định
13/2023/NĐ-CP, Luật Bảo vệ dữ liệu cá nhân): ngân hàng, y tế, nhà máy, doanh
nghiệp FDI, cơ quan nhà nước.

**Không phải mục tiêu:** cạnh tranh đại chúng với Lark, Slack, Teams, Zalo; xây
CRM/ERP; nối tài khoản Zalo hoặc Facebook cá nhân.

**Thước đo thành công:**

| Mốc | Tuần | Điều kiện                                                            |
| --- | ---- | -------------------------------------------------------------------- |
| A   | 15   | Team nội bộ dùng Nosa Chat và ứng dụng Việc hằng ngày                |
| B   | 22   | Bản demo bán hàng: chat, quản lý việc, AI, Zalo/FB, tra cứu tài liệu |
| C   | 31   | Ít nhất 1 khách thí điểm dùng hằng ngày sau 1 tháng                  |

### 1.1 Nguyên tắc bất biến (guardrails)

Mỗi task phải tự kiểm tra 8 nguyên tắc này. Vi phạm = task chưa xong.

- **G1. Không sửa lõi Zulip** (models, actions, migrations của `zerver/`) trừ
  phạm vi giao diện và thương hiệu của E0, E4 và nút mở ứng dụng Việc (E2).
  Mọi tính năng mới nằm trong service `nosa_agent/`.
- **G2. Hai database tách riêng.** Service Agent không đọc/ghi DB `zulip`; chỉ
  dùng Zulip REST API và Event API.
- **G3. Con người xác nhận.** AI không tự tạo task, không tự gửi tin ra ngoài
  (Zalo/FB) khi chưa có người xác nhận.
- **G4. Dữ liệu ở lại doanh nghiệp.** Mọi tính năng AI phải chạy được ở chế độ
  AI `off` và `local`; chế độ `cloud` chỉ bật khi khách đồng ý bằng văn bản.
  AI chỉ cộng thêm: tắt AI, chưa cấu hình hoặc nhà cung cấp lỗi thì Agent vẫn
  chạy như không có AI (ADR-016). Tính năng cần AI vẫn hiện trên giao diện
  khi không có AI, ở trạng thái vô hiệu hóa kèm lý do, không ẩn đi.
- **G5. Bot chỉ đọc channel được mời vào**, không bao giờ đọc tin nhắn riêng
  giữa người với người.
- **G6. Cập nhật được Zulip upstream.** Sau mỗi epic, `git rebase upstream/main`
  vẫn làm được với xung đột xử lý trong dưới 1 giờ.
- **G7. Không có test thì không có tính năng.** Mỗi task có test tự động trừ
  khi ghi rõ lý do là test thủ công.
- **G8. Quyền xem task theo quyền xem channel.** Ai xem được channel nhà của
  task thì xem được task; không có đường nào khác để xem task (ADR-008).

---

## 2. Theo dõi kiến trúc

Bốn bản kiến trúc dưới đây là **trạng thái mục tiêu**. Mỗi epic có mục
"Ảnh hưởng kiến trúc"; khi xong epic, cập nhật cột _Trạng thái_ ở đây.

### 2.1 Kiến trúc nghiệp vụ (Business architecture)

**Năng lực nghiệp vụ:**

| Mã  | Năng lực                                                                              | Người dùng             | Epic        | Trạng thái                                       |
| --- | ------------------------------------------------------------------------------------- | ---------------------- | ----------- | ------------------------------------------------ |
| B1  | Trao đổi nội bộ (nhóm, chủ đề, tin riêng)                                             | Nhân viên              | Có sẵn + E4 | Có sẵn                                           |
| B2  | Giao việc nhanh trong chat                                                            | Mọi người              | E1, E5      | Có (E1: lệnh `giao`, ✅, `việc của tôi`); E5 còn |
| B3  | Quản lý công việc: dự án, kanban, label, ưu tiên, checklist, file, bình luận, lịch sử | Trưởng nhóm, nhân viên | E2          | Chưa có                                          |
| B4  | Nhắc hạn và báo quá hạn                                                               | Nhân viên, trưởng nhóm | E3          | Chưa có                                          |
| B5  | Tóm tắt thông tin hằng ngày                                                           | Mọi người              | E3          | Chưa có                                          |
| B6  | Chăm sóc khách qua Zalo OA / Facebook Page                                            | CSKH                   | E6          | Chưa có                                          |
| B7  | Tra cứu tài liệu nội bộ                                                               | Mọi người              | E7          | Chưa có                                          |
| B8  | Triển khai, cập nhật cho khách doanh nghiệp                                           | Đội Nosa               | E8          | Chưa có                                          |
| B9  | Bán và hỗ trợ khách hàng                                                              | Founder                | E9          | Chưa có                                          |

**Khái niệm quản lý công việc:**

```
Dự án (tùy chọn) ── có 1 channel nhà, 1 bảng kanban
   │
Bảng (board) ── thuộc 1 dự án HOẶC 1 channel
   └── Cột (mặc định: Cần làm · Đang làm · Chờ duyệt · Xong; người dùng sửa được)
         └── Task
               ├── người phụ trách (1), người theo dõi (n)
               ├── ngày bắt đầu, hạn kết thúc
               ├── độ ưu tiên: Khẩn · Cao · Trung bình · Thấp
               ├── label (n), checklist (n mục), file/ảnh đính kèm (n)
               ├── bình luận = tin nhắn trong topic "#<mã> <tiêu đề>" của channel nhà
               └── lịch sử thao tác (mọi thay đổi)
```

Task không thuộc dự án nào thì thuộc bảng của channel nơi nó được tạo. Giao
việc trong chat không ở channel nào có bảng → đưa vào bảng của channel đó (tạo
bảng tự động).

**Vai trò:**

| Vai trò            | Ánh xạ Zulip                                 | Quyền trong Agent                                    |
| ------------------ | -------------------------------------------- | ---------------------------------------------------- |
| Owner doanh nghiệp | Owner                                        | Cấu hình AI, channel cho AI đọc, kết nối Zalo/FB     |
| Quản trị           | Administrator                                | Như Owner; tạo/xóa dự án                             |
| Quản lý dự án      | Người tạo dự án hoặc được chỉ định           | Sửa cột, label, thành viên dự án                     |
| Trưởng nhóm        | Moderator hoặc thành viên nhóm `truong-nhom` | Nhận báo quá hạn, giao lại việc                      |
| Nhân viên          | Member                                       | Tạo/sửa task trong bảng mình xem được (G8)           |
| Khách              | Guest                                        | Chỉ xem task trong channel được mời, không tạo dự án |

**Luồng nghiệp vụ chính:**

```
Giao việc:  "@Trợ lý giao @A việc X hạn T" ──► Task(Cần làm) trên bảng của channel
            Kéo thẻ sang "Xong" / thả ✅ / gõ "xong" ──► bot báo vào topic của task
Bình luận:  Viết trong ứng dụng Việc ══ gửi tin vào topic "#123 X" ══ thấy được trong chat
Nhắc việc:  Cron ──► sắp hạn ──► DM người phụ trách · quá hạn ──► DM trưởng nhóm
CSKH:       Khách nhắn Zalo OA/FB ──► topic "khách <tên>" ──► AI soạn nháp
            Nhân viên thả 👍 ──► Bot gửi ra Zalo/FB
```

**Mô hình doanh thu (dự kiến, 🧑 chốt ở E9):** phí triển khai + bản quyền và
bảo trì theo năm + gói hỗ trợ; tùy chọn cloud riêng đặt tại Việt Nam.

### 2.2 Kiến trúc dữ liệu (Data architecture)

**Nguyên tắc:** DB `zulip` thuộc Zulip, không đụng vào. DB `nosa_agent` thuộc
service Agent. Liên kết qua ID của Zulip (`zulip_user_id`, `stream_id`,
`zulip_message_id`), không có foreign key chéo DB. **Bình luận và file đính kèm
nằm trong Zulip** (tin nhắn, `user_uploads`); `nosa_agent` chỉ lưu tham chiếu.

**Các bảng trong `nosa_agent` (mục tiêu):**

| Bảng                           | Cột chính                                                                                                                                                                                                                                                                                                                                                                                                       | Epic        |
| ------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------- |
| `projects`                     | id, name, description, home_stream_id, owner_zulip_id, archived_at, created_at                                                                                                                                                                                                                                                                                                                                  | E2          |
| `project_members`              | project_id, zulip_user_id, role (`manager`/`member`)                                                                                                                                                                                                                                                                                                                                                            | E2          |
| `boards`                       | id, project_id (null được), stream_id (null được), name; ràng buộc: đúng một trong hai                                                                                                                                                                                                                                                                                                                          | E1          |
| `board_columns`                | id, board_id, name, position, is_done_column, wip_limit (null)                                                                                                                                                                                                                                                                                                                                                  | E1          |
| `tasks`                        | id, board_id, column_id, position, number (mã theo tổ chức), title, description, assignee_zulip_id, creator_zulip_id, priority (`urgent`/`high`/`medium`/`low`), start_at, due_at (timestamptz), status (`pending_confirm`/`active`/`done`/`cancelled`), home_stream_id, topic_name, source_message_id, parent_task_id (null), recurrence_rule (null), created_at, updated_at, done_at, version (khóa lạc quan) | E1, E2      |
| `task_watchers`                | task_id, zulip_user_id                                                                                                                                                                                                                                                                                                                                                                                          | E2          |
| `labels`                       | id, board_id, name, color                                                                                                                                                                                                                                                                                                                                                                                       | E2          |
| `task_labels`                  | task_id, label_id                                                                                                                                                                                                                                                                                                                                                                                               | E2          |
| `checklist_items`              | id, task_id, text, position, done, done_by, done_at                                                                                                                                                                                                                                                                                                                                                             | E2          |
| `task_attachments`             | id, task_id, zulip_upload_path, filename, content_type, size, uploaded_by, created_at                                                                                                                                                                                                                                                                                                                           | E2          |
| `task_events`                  | id, task_id, actor_zulip_id, kind, field, old_value jsonb, new_value jsonb, created_at; **không sửa, không xóa**                                                                                                                                                                                                                                                                                                | E1          |
| `saved_filters`                | id, zulip_user_id, board_id (null), name, filter jsonb                                                                                                                                                                                                                                                                                                                                                          | E2          |
| `task_templates`               | id, project_id (null), name, payload jsonb                                                                                                                                                                                                                                                                                                                                                                      | Backlog     |
| `agent_settings`               | key, value jsonb, updated_by, updated_at                                                                                                                                                                                                                                                                                                                                                                        | E1          |
| `reminders_sent`               | id, task_id, kind (`due_soon`/`overdue`/`start`), sent_at                                                                                                                                                                                                                                                                                                                                                       | E3          |
| `daily_summaries`              | id, stream_id, day, used_ai, sent_at                                                                                                                                                                                                                                                                                                                                                                            | E3          |
| `ai_usage`                     | id, feature, user_zulip_id, provider, model, input_tokens, output_tokens, ok, error, created_at                                                                                                                                                                                                                                                                                                                 | E3          |
| `external_contacts`            | id, platform (`zalo`/`facebook`), external_user_id, display_name, created_at                                                                                                                                                                                                                                                                                                                                    | E6          |
| `external_conversations`       | id, contact_id, stream_id, topic, last_inbound_at                                                                                                                                                                                                                                                                                                                                                               | E6          |
| `external_messages`            | id, conversation_id, direction, external_message_id, body, zulip_message_id, created_at                                                                                                                                                                                                                                                                                                                         | E6          |
| `reply_drafts`                 | id, conversation_id, draft_message_id, body, status (`pending`/`approved`/`sent`/`rejected`), approved_by, sent_at                                                                                                                                                                                                                                                                                              | E6          |
| `documents`, `document_chunks` | id, source, title, chunk, embedding                                                                                                                                                                                                                                                                                                                                                                             | E7, ADR-006 |

**Phân loại dữ liệu:**

| Loại                                | Ví dụ                                | Lưu ở                                           | Thời hạn giữ                     |
| ----------------------------------- | ------------------------------------ | ----------------------------------------------- | -------------------------------- |
| Dữ liệu chat nội bộ, bình luận task | Tin nhắn                             | DB `zulip`                                      | Theo chính sách khách            |
| File, ảnh đính kèm task             | Upload                               | Kho upload của Zulip                            | Theo chính sách khách            |
| Dữ liệu công việc                   | tasks, task_events…                  | `nosa_agent`                                    | Theo chính sách khách            |
| Dữ liệu cá nhân của khách hàng cuối | external_contacts, external_messages | `nosa_agent`                                    | 🧑 chốt ở E6 (mặc định 24 tháng) |
| Bí mật                              | Token bot, token Zalo/FB             | Biến môi trường / file secret, **không** lưu DB | Xoay vòng khi nghỉ việc          |
| API key AI                          | Cấu hình AI của tổ chức              | `agent_settings`, mã hóa bằng `NOSA_SECRET_KEY` | Xoay vòng khi nghỉ việc          |

**Luồng dữ liệu ra ngoài doanh nghiệp (phải liệt kê đầy đủ):**

| Luồng                            | Điều kiện                                                | Epic           |
| -------------------------------- | -------------------------------------------------------- | -------------- |
| Nội dung tin → nhà cung cấp AI   | Chỉ khi chế độ AI là `cloud`                             | E3, E5, E6, E7 |
| Tin trả lời → Zalo OA / Facebook | Chỉ sau khi duyệt                                        | E6             |
| Thông báo đẩy → APNs / FCM       | Chỉ metadata tối thiểu, không nội dung khi khách yêu cầu | E8             |

### 2.3 Kiến trúc hệ thống (System architecture)

```
                ┌──────────── Nosa Chat (Zulip, lõi giữ nguyên) ───────────┐
Trình duyệt ──► │ nginx → Django/uWSGI · Tornado · RabbitMQ workers         │
App di động ──► │ Bot "Trợ lý" (generic bot) · nút "Việc" ở sidebar         │
                └───┬───────────────────────────────┬───────────────────────┘
                    │ REST API + Event API           │ cùng tên miền:
                    │                                │ /viec/ → ứng dụng Việc
                ┌───▼────────────────────────────────▼──────────────────────┐
                │ nosa_agent (Python 3, thư mục nosa_agent/)                 │
                │  listener   : nghe event, phân lệnh, đồng bộ bình luận     │
                │  commands   : giao / việc của tôi / xong                   │
                │  domain     : quy tắc nghiệp vụ task (dùng chung bot + web)│
                │  web_api    : REST API cho ứng dụng Việc + SSE realtime    │
                │  web_ui     : ứng dụng Việc (kanban, danh sách, lịch)      │
                │  scheduler  : nhắc việc, tóm tắt, việc lặp lại             │
                │  ai         : off | local | cloud                          │
                │  bridge     : webhook Zalo OA, Facebook                    │
                │  store      : SQLAlchemy + Alembic                         │
                └───┬──────────────┬──────────────┬─────────────────────────┘
        Postgres: DB nosa_agent   Claude API /   Zalo OA API,
        (cùng máy chủ với zulip)  model nội bộ   Meta Graph API
```

**Thành phần:**

| Thành phần                                   | Công nghệ                                                                     | Epic       | Trạng thái                                                      |
| -------------------------------------------- | ----------------------------------------------------------------------------- | ---------- | --------------------------------------------------------------- |
| Lõi chat                                     | Zulip 14.0-dev                                                                | Có sẵn     | Có sẵn                                                          |
| Thương hiệu, giao diện kiểu Zalo, nút "Việc" | Sửa `web/`, `templates/`, `static/`                                           | E0, E2, E4 | Một phần: thương hiệu Uway Chat, Việt hóa, general chat (E0) \| |
| Service Agent (bot, scheduler)               | Python 3.10+, httpx (REST/Event API), SQLAlchemy 2, Alembic, APScheduler (E3) | E1–E7      | Một phần: listener, commands, domain, store (E1)                |
| API ứng dụng Việc                            | FastAPI (ADR-009), SSE cho realtime                                           | E2         | Một phần: xác thực, CSRF, xem task, hoàn thành/mở lại (E2-T02)  |
| Giao diện ứng dụng Việc                      | React + Vite + TypeScript (ADR-010)                                           | E2         | Chưa có                                                         |
| Xác thực ứng dụng Việc                       | Phiên đăng nhập Zulip, `web_api` kiểm tra qua `/json/users/me` (ADR-011)      | E2         | Chưa có                                                         |
| Webhook Zalo/FB                              | FastAPI sau nginx                                                             | E6         | Chưa có                                                         |
| Lớp AI                                       | `AIService`: API kiểu OpenAI hoặc Anthropic, cấu hình chung cho tổ chức       | E3         | Có: cài đặt AI, kiểm tra kết nối, `ai_usage` (E3-T01)           |
| App di động                                  | Fork zulip-flutter, đổi thương hiệu; ứng dụng Việc mở dạng web                | E8         | Chưa có                                                         |
| Dịch vụ push riêng                           | APNs + FCM                                                                    | E8         | Chưa có                                                         |
| Bộ cài                                       | Script/Ansible hoặc mở rộng Puppet                                            | E8         | Chưa có                                                         |

**Quy tắc:** `domain` là nơi duy nhất chứa quy tắc nghiệp vụ task (đổi trạng
thái, quyền, ghi `task_events`). Bot và `web_api` đều gọi `domain`, không ghi
DB trực tiếp. Tương tự quy tắc `zerver/actions/` của Zulip.

**Endpoint Zulip mà Agent dùng** (ghi thêm khi bắt đầu dùng endpoint mới):
`POST /messages`, `GET /messages`, `POST /register` + `GET /events`,
`GET /users`, `GET /users/{id}`, `GET /user_groups`, `GET /users/me`,
`GET /users/me/subscriptions`, `GET /streams/{id}/members`,
`POST /user_uploads` (gọi từ trình duyệt bằng phiên của người dùng),
`GET /json/users/me` (gọi từ `web_api` bằng cookie phiên của người dùng,
ADR-011).

### 2.4 Kiến trúc vận hành (Ops architecture)

| Hạng mục                    | Môi trường dev                                       | Production (khách)                                                                        | Epic       |
| --------------------------- | ---------------------------------------------------- | ----------------------------------------------------------------------------------------- | ---------- |
| Chạy Zulip                  | Vagrant + Colima, `./tools/run-dev`                  | Bộ cài Zulip chuẩn + bản Nosa                                                             | E8         |
| Chạy Agent và ứng dụng Việc | `python -m nosa_agent` trong Vagrant; proxy `/viec/` | Dịch vụ supervisord/systemd sau nginx của Zulip                                           | E1, E2, E8 |
| Database                    | Postgres dev của Zulip, thêm DB `nosa_agent`         | Cùng máy chủ Postgres, user riêng, `CONNECTION LIMIT 20`                                  | E0         |
| File đính kèm               | Kho upload dev của Zulip                             | Kho upload của Zulip (đĩa hoặc S3 nội bộ)                                                 | E2         |
| Bí mật                      | File `.env` không commit                             | `/etc/nosa/agent.env`, quyền 600                                                          | E1, E8     |
| Backup                      | Không bắt buộc                                       | Backup Zulip chuẩn (gồm upload) **+** `pg_dump nosa_agent` hằng ngày, thử restore mỗi quý | E1, E8     |
| Log                         | stdout                                               | Log xoay vòng, không ghi nội dung tin nhắn hay task ở mức INFO                            | E1         |
| Giám sát                    | Không                                                | `/healthz` của Agent, cảnh báo ổ đĩa, lỗi API                                             | E8         |
| Cập nhật                    | `git rebase upstream/main`                           | Quy trình cập nhật E8-T04, có rollback                                                    | E8         |
| Bảo mật                     | —                                                    | Bản vá Zulip trong 7 ngày kể từ khi phát hành                                             | E8         |

---

## 3. Nhật ký quyết định kiến trúc (ADR)

| ID      | Quyết định                                                                                                                                                                                                                                                                                                                                                                                                                                                   | Lý do                                                                                                                                                                 | Trạng thái                                                                                                                                                            |
| ------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| ADR-001 | Tính năng mới nằm trong service riêng, không sửa lõi Zulip                                                                                                                                                                                                                                                                                                                                                                                                   | Giữ khả năng nhận bản vá upstream (G1, G6)                                                                                                                            | Đã chốt                                                                                                                                                               |
| ADR-002 | Postgres, cùng máy chủ với Zulip, DB và user riêng `nosa_agent`                                                                                                                                                                                                                                                                                                                                                                                              | Không thêm hệ thống mới; cách ly quyền; tách được sau này                                                                                                             | Đã chốt                                                                                                                                                               |
| ADR-003 | Agent nói chuyện với Zulip chỉ qua REST/Event API                                                                                                                                                                                                                                                                                                                                                                                                            | Không phụ thuộc schema nội bộ của Zulip                                                                                                                               | Đã chốt                                                                                                                                                               |
| ADR-004 | Code Agent đặt ở thư mục `nosa_agent/` trong repo này                                                                                                                                                                                                                                                                                                                                                                                                        | Thư mục mới không gây conflict khi rebase; một repo dễ triển khai                                                                                                     | Đã chốt (founder 2026-12-05)                                                                                                                                          |
| ADR-005 | Giao diện chat chỉnh ở mức B (CSS và chỉnh template nhỏ, giữ cập nhật được Zulip), **hướng Slack**: sidebar xám ấm, khung tin nhắn trắng, tin nhắn dạng dòng phẳng với avatar vuông bo góc, nhãn ngày dạng viên thuốc, ô soạn tin bo góc; chỉ thiết kế giao diện sáng; giữ topic là tính năng nâng cao (nhãn "Chủ đề") | Gọn, quen với dân văn phòng, ít đụng lõi Zulip | Đã chốt (founder 2026-12-08), thay hướng A "gần Zalo" (2026-12-05) |
| ADR-006 | Tra cứu tài liệu dùng `pgvector` hay tìm kiếm full-text                                                                                                                                                                                                                                                                                                                                                                                                      | `pgvector` cần cài extension lên máy chủ Postgres chung                                                                                                               | Mở, chốt ở E7                                                                                                                                                         |
| ADR-007 | Model AI nội bộ cho `AI_MODE=local`                                                                                                                                                                                                                                                                                                                                                                                                                          | Phụ thuộc phần cứng của khách                                                                                                                                         | Mở, chốt ở E8                                                                                                                                                         |
| ADR-008 | Mỗi task có một **channel nhà**; bình luận task là tin nhắn trong topic `#<mã> <tiêu đề>` của channel đó; quyền xem task = quyền xem channel nhà                                                                                                                                                                                                                                                                                                             | Dùng lại realtime, @nhắc, thông báo, tìm kiếm, upload, app di động của Zulip; không phải tự xây hệ thống bình luận và phân quyền                                      | Đã chốt (founder 2026-12-05)                                                                                                                                          |
| ADR-009 | API ứng dụng Việc dùng FastAPI trong cùng service                                                                                                                                                                                                                                                                                                                                                                                                            | Một service, một bộ quy tắc `domain`; dùng chung cho webhook E6                                                                                                       | Đề xuất                                                                                                                                                               |
| ADR-010 | Framework giao diện ứng dụng Việc: **React + Vite + TypeScript**, kéo thả bằng `@dnd-kit`; mã ở `nosa_agent/web_ui/`                                                                                                                                                                                                                                                                                                                                         | Cần kéo thả, cập nhật realtime; Zulip không dùng React nên không có gì dùng lại                                                                                       | Đã chốt (founder 2026-12-05), xem `docs/nosa/viec-auth.md`                                                                                                            |
| ADR-011 | Ứng dụng Việc chạy ở `/viec/` cùng tên miền (nginx `app.d`, không sửa lõi); `web_api` tự gọi `/json/users/me` bằng cookie phiên Zulip ở mỗi request, không cache; chống CSRF bằng `X-CSRFToken` khớp cookie CSRF của Zulip + kiểm tra `Origin`                                                                                                                                                                                                               | Không phải đăng nhập lại; không lưu mật khẩu                                                                                                                          | Đã chốt (founder 2026-12-05) sau spike E2-T01; `auth_request` bị loại vì `/json/users/me` không trả danh tính trong header. Ghi chú bảo mật: `docs/nosa/viec-auth.md` |
| ADR-012 | Ghi đồng thời: khóa lạc quan bằng cột `tasks.version`                                                                                                                                                                                                                                                                                                                                                                                                        | Hai người kéo cùng một thẻ không ghi đè nhau                                                                                                                          | Đề xuất                                                                                                                                                               |
| ADR-013 | Channel chat thường mặc định "General chat" (không topic); khi channel có bảng kanban hoặc là channel nhà của dự án thì Agent đổi `topics_policy` của channel đó sang `allow_empty_topic` qua API                                                                                                                                                                                                                                                            | Gỡ mâu thuẫn giữa E0-T04 (không topic) và ADR-008 (bình luận task cần topic), mà vẫn giữ G8                                                                           | Đề xuất theo phương án (a)                                                                                                                                            |
| ADR-015 | Bản dịch tiếng Việt chung (không phải thuật ngữ riêng của Nosa) được đóng góp ngược lên dự án dịch của Zulip trên Transifex; thuật ngữ riêng của Nosa (Nhóm, Chủ đề, Việc…) nằm trong lớp ghi đè của fork                                                                                                                                                                                                                                                    | Bản dịch từ upstream được đồng bộ vào `locale/` mỗi lần cập nhật Zulip; nếu chỉ sửa trong fork sẽ bị ghi đè hoặc conflict liên tục. Đóng góp ngược còn giúp cộng đồng | Đề xuất, 🧑 xác nhận; cách làm lớp ghi đè chốt trong E0-T07                                                                                                           |
| ADR-014 | Ứng dụng Việc trong app di động: app đăng nhập bằng API key, không có cookie phiên trình duyệt, nên ADR-011 có thể không dùng được trong app. Phương án dự phòng: bot hoặc app cấp link đăng nhập một lần (token ngắn hạn, dùng một lần, ràng buộc người dùng)                                                                                                                                                                                               | App di động là kênh chính của nhân viên hiện trường                                                                                                                   | Hoãn: founder chọn làm bản web trước (2026-12-05); phương án dự phòng ghi ở `docs/nosa/viec-auth.md`                                                                  |
| ADR-016 | Một cấu hình AI chung cho cả tổ chức (chế độ, nhà cung cấp, Base URL, model, API key), do Owner hoặc Quản trị điền trong trang "Cài đặt AI" của ứng dụng Việc, có link từ Cài đặt tổ chức của Zulip. Hai kiểu API: tương thích OpenAI (OpenAI, Gemini, DeepSeek, Ollama, vLLM…) và Anthropic. API key lưu trong `agent_settings`, mã hóa bằng `NOSA_SECRET_KEY`, không bao giờ trả ra API. AI chỉ cộng thêm: lỗi hoặc tắt thì tính năng chạy như không có AI | Chưa chọn nhà cung cấp AI; Owner cần đổi AI mà không phải sửa file trên máy chủ                                                                                       | Đã chốt (founder 2026-12-08); thay biến `AI_MODE` và ngoại lệ cho quy tắc "bí mật không lưu DB"                                                                       |

---

## 4. Thứ tự thực hiện và điểm dừng

```
E0 ─► E1 ─► E2 (ứng dụng Việc) ─► E3 ─► E5 ─► E6 ─► E7 ─► E8 ─► E9
              E4 (giao diện chat kiểu Zalo) chạy song song với E2/E3
E0-T06 (thủ tục Zalo/Meta, 🧑) chạy song song từ đầu, phải xong trước E6-T03
```

| Epic | Tên                                         | Tuần                                |
| ---- | ------------------------------------------- | ----------------------------------- |
| E0   | Nền tảng, thương hiệu, Việt hóa             | 1–2 (Việt hóa song song đến tuần 4) |
| E1   | Lõi công việc và bot giao việc              | 3–4                                 |
| E2   | Ứng dụng Việc: dự án, kanban, chi tiết task | 5–13                                |
| E3   | Nhắc việc, việc lặp lại, tóm tắt sáng       | 14                                  |
| E4   | Giao diện chat kiểu Zalo                    | 10–14 (song song)                   |
| —    | **Mốc A**                                   | **15**                              |
| E5   | AI tự phát hiện việc                        | 15–16                               |
| E6   | Cầu nối Zalo OA và Facebook Page            | 17–20                               |
| E7   | Tra cứu tài liệu nội bộ                     | 21–22                               |
| —    | **Mốc B**                                   | **22**                              |
| E8   | Đóng gói thương mại, bảo mật, thử tải       | 20–25                               |
| E9   | Thí điểm khách hàng                         | 26–31                               |
| —    | **Mốc C**                                   | **31**                              |

Ước lượng cho 1–2 lập trình viên. Xem lại toàn bộ lịch sau mỗi mốc.

**Khi được yêu cầu "chạy hết kế hoạch", AI agent làm theo quy trình:**

1. Đọc mục 1, 2, 3 và nhật ký tiến độ. Rebase lên `upstream/main` nếu đã quá 7
   ngày.
2. Chọn task `[ ]` đầu tiên có đủ phụ thuộc. Nếu task có `🧑` mà chưa có câu trả
   lời trong mục 9 thì **dừng và hỏi**.
3. Làm task, chạy toàn bộ test chấp nhận của task đó **và** bộ test hồi quy của
   các epic trước (mục 7).
4. Tự kiểm tra G1–G8. Ghi bằng chứng vào nhật ký. Commit theo quy tắc commit
   của repo (mỗi commit một ý).
5. Hết epic: cập nhật bảng trạng thái trong mục 2, chạy kiểm tra lệch mục tiêu
   (mục 8).
6. **Dừng hẳn** khi: test fail mà không rõ nguyên nhân sau 2 lần thử, cần thay
   đổi ADR, cần sửa lõi Zulip ngoài phạm vi G1, hoặc gặp task `🧑`.

Lưu ý thực tế: kế hoạch **không thể** chạy một lèo đến hết vì có các bước cần
con người (tài khoản Zalo OA, Meta, Apple, Google; quyết định sản phẩm; khách
thí điểm). Mục tiêu là chạy liên tục giữa các điểm dừng đó.

---

## 5. Danh sách epic và task

### E0. Nền tảng và thương hiệu (tuần 1–2)

**Mục tiêu:** sản phẩm mang tên Nosa Chat, chat mặc định kiểu Zalo, hạ tầng DB
cho Agent sẵn sàng.
**Ảnh hưởng kiến trúc:** Hệ thống (thương hiệu), Dữ liệu (DB mới), Vận hành
(dev setup).

- [x] **E0-T01 🧑 Chốt thương hiệu.** (Uway Chat, màu `#008253`, logo tạm `static/images/nosa/uway-icon.svg`; tên miền để E8.) Tên hiển thị, logo (SVG + PNG các cỡ),
      màu chủ đạo, tên miền.
  - AT-E0-01: Có file logo trong `static/images/nosa/` và bảng màu ghi trong
    mục 9.
- [x] **E0-T02 Lập danh sách điểm thương hiệu Zulip.** `git grep` tên "Zulip"
      trong `templates/`, `web/`, `static/`, email templates, `manifest.json`;
      phân loại: phải đổi / giữ (thông báo bản quyền, Apache 2.0) / để sau.
  - AT-E0-02: File `docs/nosa/branding-inventory.md` liệt kê đủ, có lý do cho
    mục "giữ".
- [x] **E0-T03 Đổi thương hiệu giao diện.** Thay logo, favicon, tên ở các điểm
      "phải đổi". Giữ `LICENSE`, `NOTICE`.
  - AT-E0-03: `git grep -i "zulip"` trên các file giao diện hiển thị cho người
    dùng chỉ còn mục đã ghi "giữ".
  - AT-E0-04: Ảnh chụp trang đăng nhập, trang chính, email mẫu (sáng/tối,
    desktop và rộng 400px) không còn logo Zulip.
  - AT-E0-05: `./tools/lint` và `./tools/test-js-with-node` pass.
- [x] **E0-T04 General chat mặc định.** Hiện trạng đã kiểm tra trong code:
      cấp tổ chức (`RealmTopicsPolicyEnum`) chỉ có `allow_empty_topic` và
      `disable_empty_topic`; chế độ `empty_topic_only` chỉ có ở từng channel
      (`StreamTopicsPolicyEnum`). Bước 1 (không sửa code): đặt tổ chức
      `allow_empty_topic`. Bước 2: đổi giá trị mặc định của ô "topics policy"
      trong form tạo channel ở `web/` thành `empty_topic_only`. Không thêm giá trị
      enum mới vào model; nếu bắt buộc phải sửa model thì dừng, ghi ADR.
      Channel có bảng kanban hoặc là channel nhà của dự án sẽ được bật lại chế độ
      có topic (ADR-013, task E2-T05a).
  - AT-E0-06: Tạo channel mới qua giao diện → gửi tin không cần nhập chủ đề.
  - AT-E0-07: Người dùng vẫn đổi được channel sang chế độ có topic.
- [x] **E0-T05 Tạo DB `nosa_agent`.** Script `nosa_agent/scripts/create_db.sh`
      tạo database, user, `CONNECTION LIMIT`, quyền chỉ trên DB đó.
  - AT-E0-08: User `nosa_agent` **không** `SELECT` được bảng nào trong DB
    `zulip` (test trả lỗi permission denied).
  - AT-E0-09: Chạy script hai lần không lỗi (idempotent).
- [~] **E0-T06 🧑 Nộp hồ sơ Zalo OA và Meta.** (Đã chuẩn bị cấu hình `nosa_agent/.env.example` và hướng dẫn `docs/nosa/zalo-meta-setup.md`; nộp hồ sơ trước E6-T03, không chặn E0.) Tạo Zalo OA, Facebook Page, app
  Meta, ứng dụng Zalo Developer; ghi ngày nộp và người phụ trách vào mục 9.
  - AT-E0-10: Có app ID ở môi trường thử nghiệm (không ghi secret vào repo).
- [x] **E0-T07 Việt hóa giao diện** (chạy song song tuần 1–4, không chặn E1).
      Hiện trạng đã kiểm tra trong repo: tiếng Việt (`locale/vi`) mới dịch
      khoảng 29% theo `locale/language_name_map.json`; phía web
      (`locale/vi/translations.json`) có 593/2.335 chuỗi đã dịch; phía server
      (`locale/vi/LC_MESSAGES/django.po`) còn phần lớn chuỗi trống. Thứ tự ưu tiên:
      màn hình đăng nhập và đăng ký → sidebar, soạn tin, danh sách tin → cài đặt cá
      nhân → cài đặt tổ chức → email thông báo → thông báo lỗi. Dùng bảng thuật ngữ
      thống nhất `docs/nosa/glossary-vi.md` (Channel, Topic, DM… dịch thế nào), khớp
      với từ ngữ của E4. Cách đưa bản dịch vào theo ADR-015.
  - AT-E0-11: Bảng thuật ngữ có ≥ 50 thuật ngữ, được founder duyệt (🧑).
  - AT-E0-12: 100% chuỗi ở các màn hình ưu tiên 1–3 đã dịch (kiểm tra bằng
    script đếm chuỗi trống và ảnh chụp với ngôn ngữ Tiếng Việt).
  - AT-E0-13: Tổng tỉ lệ dịch phía web ≥ 90%, phía server ≥ 80%.
  - AT-E0-14: Chuỗi có biến (`{name}`, `%(count)s`) và số nhiều giữ đúng cú
    pháp; `./tools/lint` và kiểm tra biên dịch bản dịch pass.
  - AT-E0-15: Giao diện tiếng Việt không bị tràn chữ ở nút, menu (chữ tiếng Việt
    thường dài hơn tiếng Anh): ảnh chụp desktop và 400px.
- [x] **E0-T08 Tiếng Việt là ngôn ngữ mặc định.** Đặt `default_language = "vi"`
      cho tổ chức (cấu hình qua cài đặt tổ chức, không sửa model); người dùng mới
      mặc định tiếng Việt; người dùng vẫn đổi được ngôn ngữ trong cài đặt cá nhân;
      trang đăng nhập hiển thị tiếng Việt theo trình duyệt hoặc theo tổ chức.
  - AT-E0-16: Tạo người dùng mới → giao diện và email chào mừng bằng tiếng Việt.
  - AT-E0-17: Đổi sang English trong cài đặt cá nhân → toàn bộ giao diện đổi
    theo, tải lại vẫn giữ.
  - AT-E0-18: Bot "Trợ lý" trả lời theo ngôn ngữ của người dùng (tiếng Việt mặc
    định, English nếu người dùng chọn English).
- [x] **E0-T09 Định dạng Việt Nam.** Múi giờ mặc định `Asia/Ho_Chi_Minh`, ngày
      dạng `dd/mm/yyyy`, giờ 24h, tuần bắt đầu từ thứ 2 (dùng trong lịch của E2).
  - AT-E0-19: Ngày giờ trong chat, ứng dụng Việc, email đều theo định dạng trên.

**Xong epic khi:** AT-E0-* pass, G6 kiểm tra bằng một lần rebase thử.

### E1. Lõi công việc và bot giao việc (tuần 3–4)

**Mục tiêu:** mô hình dữ liệu task đầy đủ cho E2 ngay từ đầu; giao, xem, hoàn
thành việc trong chat.
**Ảnh hưởng kiến trúc:** Nghiệp vụ B2; Dữ liệu `boards`, `board_columns`,
`tasks`, `task_events`, `agent_settings`; Hệ thống `listener`, `commands`,
`domain`, `store`; Vận hành chạy Agent, backup.

- [x] **E1-T01 Khung service.** Cấu trúc `nosa_agent/` (package, cấu hình từ
      biến môi trường, logging, `pytest`, `ruff`, `mypy --strict`), lệnh
      `python -m nosa_agent`.
  - AT-E1-01: `pytest` chạy được với 0 test fail; `mypy --strict` pass.
  - AT-E1-02: Thiếu biến môi trường bắt buộc → thoát với thông báo rõ ràng.
- [x] **E1-T02 Store và migration.** SQLAlchemy + Alembic cho `boards`,
      `board_columns`, `tasks` (đủ cột ở mục 2.2, kể cả cột dùng ở E2), `task_events`,
      `agent_settings`.
  - AT-E1-03: `alembic upgrade head` rồi `downgrade base` trên DB trống không
    lỗi.
  - AT-E1-04: Ràng buộc `status`, `priority` chỉ nhận giá trị hợp lệ;
    `boards` thuộc đúng một trong dự án hoặc channel; `start_at <= due_at`.
- [x] **E1-T03 Lớp `domain`.** Hàm nghiệp vụ: tạo task, đổi cột, đổi người
      phụ trách, hoàn thành, mở lại; mỗi hàm kiểm tra quyền (G8), tăng `version`,
      ghi `task_events` trong cùng transaction.
  - AT-E1-05: Mọi thay đổi field của task sinh đúng một `task_events` có
    `old_value` và `new_value`.
  - AT-E1-06: Cập nhật với `version` cũ → lỗi xung đột, dữ liệu không đổi
    (ADR-012).
  - AT-E1-07: Không có đoạn code nào ngoài `domain` ghi bảng `tasks` (kiểm tra
    bằng test quét import).
- [x] **E1-T04 Tạo bot và listener.** Hướng dẫn tạo bot "Trợ lý" (generic bot)
      trên dev server; listener đăng ký event queue, tự kết nối lại khi queue hết
      hạn.
  - AT-E1-08: Ngắt kết nối giả lập → listener tự đăng ký lại, không mất tin.
  - AT-E1-09: Bot không nhận event tin riêng giữa người khác (G5).
- [x] **E1-T05 Bộ phân tích lệnh "giao".** Cú pháp:
      `@Trợ lý giao @người <nội dung> [từ <thời điểm>] [hạn <thời điểm>] [!khẩn|!cao]`.
      Hỗ trợ "hôm nay", "mai", "thứ 2…chủ nhật", "dd/mm", "dd/mm hh:mm"; múi giờ
      `Asia/Ho_Chi_Minh`.
  - AT-E1-10: Bảng test ≥ 30 câu mẫu tiếng Việt (có dấu, không dấu, viết tắt)
    cho ra đúng người nhận, ngày bắt đầu, hạn, độ ưu tiên.
  - AT-E1-11: "thứ 6" gõ vào thứ 6 lúc 18h → hiểu là thứ 6 tuần sau; quy tắc
    ghi trong docstring.
  - AT-E1-12: Câu không hợp lệ → bot trả lời hướng dẫn cú pháp, không tạo task.
- [x] **E1-T06 Tạo task từ chat.** Gọi `domain`; task vào cột đầu tiên của bảng
      thuộc channel (tạo bảng với 4 cột mặc định nếu chưa có); bot tạo topic
      `#<mã> <tiêu đề>` trong channel nhà, đăng thẻ tóm tắt; DM người nhận.
  - AT-E1-13: Một lệnh tạo đúng 1 task kể cả khi event bị gửi lại (idempotency
    theo `source_message_id`).
  - AT-E1-14: Người nhận đã bị deactivate hoặc không xem được channel → báo
    lỗi, không tạo task (G8).
- [x] **E1-T07 "Việc của tôi" trong chat.** DM bot "việc của tôi" → việc đang
      mở, sắp theo hạn rồi ưu tiên, có link topic task và link ứng dụng Việc.
  - AT-E1-15: Chỉ hiện việc của chính người hỏi.
  - AT-E1-16: Hơn 20 việc → phân trang, không vượt giới hạn độ dài tin.
- [x] **E1-T08 Hoàn thành từ chat.** Thả ✅ vào thẻ của bot hoặc gõ "xong"
      trong topic task → chuyển sang cột "Xong".
  - AT-E1-17: Người không có quyền thả ✅ → không đổi trạng thái.
  - AT-E1-18: Gỡ ✅ trong 5 phút → mở lại task về cột trước đó.
- [x] **E1-T09 Xử lý dữ liệu lệch.** Tin gốc hoặc topic bị xóa/đổi tên, người
      dùng bị deactivate, channel bị archive.
  - AT-E1-19: Topic task bị đổi tên → task cập nhật `topic_name` theo event.
  - AT-E1-20: Channel nhà bị archive → task chỉ đọc, hiển thị lý do.
- [x] **E1-T10 Vận hành dev.** Script chạy Agent cùng `run-dev`, script backup
      `pg_dump nosa_agent`, tài liệu `nosa_agent/README.md`.
  - AT-E1-21: Backup rồi restore sang DB trống → dữ liệu khớp.
  - AT-E1-22: Log mức INFO không chứa nội dung tin nhắn hay task.

**Xong epic khi:** AT-E1-* pass; thử thật trên dev: giao một việc mất dưới 15
giây.

### E2. Ứng dụng Việc: dự án, kanban, chi tiết task (tuần 5–13)

**Mục tiêu:** màn hình quản lý công việc đầy đủ, liền mạch với chat.
**Ảnh hưởng kiến trúc:** Nghiệp vụ B3; Dữ liệu `projects`, `project_members`,
`labels`, `task_labels`, `task_watchers`, `checklist_items`,
`task_attachments`, `saved_filters`; Hệ thống `web_api`, `web_ui`, xác thực,
nút "Việc" trong Zulip; Vận hành proxy `/viec/`.

Giao diện ứng dụng Việc tuân theo các quy tắc kiểm thử giao diện của repo
(sáng/tối, desktop và 400px, tên dài, tiếng Việt có dấu), dùng skill
`visual-test` để chụp kiểm tra.

**Thứ tự làm (founder đổi 2026-12-06):** giao diện Việc trước, dự án sau. Sau
E2-T04 làm đợt **"Việc dùng được"**: E2-T06 → E2-T08 → E2-T10 → E2-T11 →
E2-T13 → E2-T19, kèm các API cần cho chúng, dựa trên bảng của channel (mỗi
channel một bảng, đã có từ E1). Trong đợt này bỏ các phần cần dữ liệu chưa có:
label, checklist, file, bình luận trên thẻ và lưu bộ lọc (`saved_filters`) để
lại cho E2-T12, T14, T15, T16 và sau E2-T08. Sau đợt đó mới làm E2-T05, T05a,
T07, T09, T12, T14–T18, T20, T22.

**Nền móng**

- [x] **E2-T01 Spike xác thực và chốt công nghệ** (tối đa 3 ngày). Thử nginx
      `auth_request` gọi `/json/users/me` bằng cookie phiên Zulip; thử upload qua
      `/json/user_uploads` từ trang `/viec/`; chọn framework giao diện.
  - AT-E2-01: ADR-010, ADR-011 chuyển "Đã chốt", có ghi chú bảo mật (CSRF,
    cookie, đăng xuất).
  - AT-E2-02: Đăng xuất Zulip → `/viec/` trả 401 ngay lần gọi kế tiếp.
  - AT-E2-02b: Thử mở `/viec/` từ app di động Zulip (iOS và Android) đang
    đăng nhập; ghi kết quả và chốt ADR-014. Nếu phải dùng link đăng nhập một
    lần: token hết hạn ≤ 60 giây, dùng một lần, bị từ chối khi dùng lại.
    **Hoãn** theo founder (web trước, 2026-12-05).
- [x] **E2-T02 `web_api` cơ bản.** FastAPI, xác thực theo ADR-011, chống CSRF,
      phân trang, định dạng lỗi thống nhất, tài liệu OpenAPI tự sinh.
  - AT-E2-03: Mọi endpoint từ chối request không có phiên hợp lệ.
  - AT-E2-04: Gọi API xem task của channel mình không thuộc → 404 (không lộ sự
    tồn tại) (G8).
- [~] **E2-T03 Nút "Việc" trong Zulip.** Thêm mục "Việc" ở sidebar trái mở
  `/viec/`; thay đổi tối thiểu trong `web/`, gom một commit.
  - AT-E2-05: `./tools/lint`, `./tools/test-js-with-node` pass; ảnh chụp
    sáng/tối.
- [x] **E2-T04 Realtime.** SSE từ `web_api`; mọi thay đổi qua `domain` phát sự
      kiện cho những người xem được bảng.
  - AT-E2-06: Hai trình duyệt mở cùng bảng: người A kéo thẻ → người B thấy
    trong ≤ 2 giây.
  - AT-E2-07: Người không có quyền không nhận sự kiện của bảng đó.

**Dự án và bảng**

- [ ] **E2-T05 Dự án (tùy chọn).** Tạo, sửa, lưu trữ dự án; chọn hoặc tạo
      channel nhà; thêm thành viên (đồng bộ với thành viên channel).
  - AT-E2-08: Tạo dự án → có bảng với 4 cột mặc định.
  - AT-E2-09: Task vẫn tạo được khi không có dự án (thuộc bảng channel).
  - AT-E2-10: Lưu trữ dự án → task chỉ đọc, không mất dữ liệu.
- [ ] **E2-T05a Bật topic cho channel có bảng** (ADR-013). Khi tạo bảng hoặc
      dự án trên một channel đang ở chế độ "General chat", Agent đổi
      `topics_policy` của channel qua API và thông báo trong channel. Bot cần
      thuộc nhóm `can_set_topics_policy_group`; nếu không đủ quyền thì yêu cầu
      quản trị viên làm và không tạo bảng.
  - AT-E2-10a: Tạo bảng trên channel "General chat" → channel cho phép topic,
    tin cũ không chủ đề vẫn hiển thị bình thường.
  - AT-E2-10b: Bot thiếu quyền → báo rõ cần ai làm gì, không có bảng nửa vời.
- [~] **E2-T06 Kanban.** Hiển thị cột và thẻ (tiêu đề, người phụ trách, hạn,
  ưu tiên, label, tiến độ checklist, số bình luận, số file); kéo thả giữa cột
  và trong cột; bàn phím thay thế kéo thả.
  - AT-E2-11: Kéo thả lưu đúng `column_id` và `position`; tải lại trang giữ
    nguyên thứ tự.
  - AT-E2-12: Kéo thẻ vào cột `is_done_column` → task `done`, bot báo vào
    topic.
  - AT-E2-13: Thao tác được hoàn toàn bằng bàn phím.
  - AT-E2-14: Bảng 500 thẻ cuộn mượt, tải dưới 2 giây trên dev.
- [ ] **E2-T07 Sửa cột.** Quản lý dự án thêm, đổi tên, sắp xếp, xóa cột, đặt
      cột "Xong", giới hạn số thẻ (WIP).
  - AT-E2-15: Xóa cột còn thẻ → bắt chọn cột nhận thẻ, không mất task.
  - AT-E2-16: Luôn còn ít nhất một cột "Xong".
- [~] **E2-T08 Danh sách và lọc.** Chế độ xem danh sách (bảng sắp xếp theo
  cột); lọc theo người phụ trách, label, ưu tiên, hạn (quá hạn, tuần này),
  từ khóa; lưu bộ lọc (`saved_filters`).
  - AT-E2-17: Bộ lọc giữ khi chuyển giữa kanban và danh sách.
  - AT-E2-18: Tìm "báo giá" không dấu "bao gia" vẫn ra kết quả.
- [ ] **E2-T09 Lịch và dòng thời gian.** Xem task theo lịch tháng/tuần dựa trên
      ngày bắt đầu và hạn; dòng thời gian (Gantt đơn giản) cho dự án; kéo để đổi
      ngày.
  - AT-E2-19: Task chỉ có hạn, không có ngày bắt đầu → hiển thị một ngày.
  - AT-E2-20: Kéo đổi ngày ghi `task_events`.
- [x] **E2-T10 "Việc của tôi" trên web.** Trang tổng hợp mọi task của tôi trên
      mọi bảng, nhóm theo: Quá hạn, Hôm nay, Tuần này, Sau này, Không có hạn.
  - AT-E2-21: Khớp với kết quả lệnh "việc của tôi" trong chat.

**Chi tiết task**

- [~] **E2-T11 Trang chi tiết task.** Tiêu đề, mô tả (Markdown như Zulip),
  người phụ trách, người theo dõi, ngày bắt đầu, hạn, ưu tiên, label, cột;
  sửa trực tiếp từng trường.
  - AT-E2-22: Sửa đồng thời ở hai trình duyệt → người sau nhận thông báo xung
    đột, không ghi đè (ADR-012).
  - AT-E2-23: Ngày bắt đầu sau hạn → báo lỗi ngay trên form.
- [ ] **E2-T12 Label và ưu tiên.** Tạo, sửa, xóa label theo bảng (tên, màu);
      4 mức ưu tiên có biểu tượng và màu, không chỉ dựa vào màu (hỗ trợ người mù
      màu).
  - AT-E2-24: Xóa label → gỡ khỏi các task, ghi `task_events`.
- [x] **E2-T13 Người phụ trách và người theo dõi.** Chọn từ thành viên channel
      nhà; người theo dõi nhận thông báo thay đổi.
  - AT-E2-25: Không chọn được người ngoài channel nhà (G8).
  - AT-E2-26: Đổi người phụ trách → cả người cũ và người mới nhận DM.
- [ ] **E2-T14 Checklist.** Thêm, sửa, sắp xếp, tick mục; hiển thị tiến độ;
      chuyển một mục thành task riêng.
  - AT-E2-27: Tick/bỏ tick ghi người và thời điểm.
  - AT-E2-28: Chuyển mục thành task → task mới có `parent_task_id`, mục cũ ghi
    link.
- [~] **E2-T15 File và ảnh đính kèm.** Upload (kéo thả, dán ảnh từ clipboard)
  qua kho upload của Zulip; xem trước ảnh; tải về; xóa.
  - AT-E2-29: Người không xem được channel nhà mở link file → bị từ chối (dựa
    trên quyền upload của Zulip).
  - AT-E2-30: File vượt giới hạn upload của tổ chức → thông báo rõ giới hạn.
  - AT-E2-31: Ảnh HEIC/PNG/JPG từ điện thoại hiển thị được.
- [~] **E2-T16 Bình luận trao đổi trong task** (ADR-008). Khung bình luận trong
  trang task hiển thị và gửi tin vào topic `#<mã> <tiêu đề>`; hỗ trợ @nhắc,
  emoji, file; tin gửi từ chat vào topic đó cũng hiện trong task.
  - AT-E2-32: Bình luận trên web → xuất hiện trong topic chat ≤ 2 giây, và
    ngược lại.
  - AT-E2-33: @nhắc trong bình luận → người được nhắc nhận thông báo như tin
    Zulip bình thường (cả app di động).
  - AT-E2-34: Bình luận được gửi dưới tên người viết, không phải tên bot.
- [ ] **E2-T17 Lịch sử thao tác.** Dòng thời gian trong task trộn lịch sử thay
      đổi (`task_events`) và bình luận; lọc "chỉ thay đổi" / "chỉ bình luận".
  - AT-E2-35: Mọi trường trong E2-T11 → T15 khi đổi đều hiện trong lịch sử với
    giá trị cũ → mới và người thực hiện.
  - AT-E2-36: Không có API nào sửa hoặc xóa `task_events`.

**Thông báo và hoàn thiện**

- [x] **E2-T18 Thông báo.** Bot gửi DM gộp cho người phụ trách và người theo
      dõi khi: được giao, đổi hạn, đổi cột, có bình luận mới (gộp trong 5 phút);
      người dùng chọn mức nhận trong cài đặt.
  - AT-E2-37: 10 thay đổi trong 5 phút → 1 DM gộp.
  - AT-E2-38: Người tự thay đổi không nhận thông báo về chính mình.
- [~] **E2-T19 Giao diện điện thoại.** Ứng dụng Việc dùng được ở 400px và trong
  app di động (mở dạng web).
  - AT-E2-39: Ở 400px: xem kanban (vuốt ngang giữa cột), mở task, bình luận,
    upload ảnh từ camera.
- [ ] **E2-T20 Xuất dữ liệu.** Xuất task của bảng hoặc dự án ra CSV/Excel.
  - AT-E2-40: Mở file bằng Excel, tiếng Việt không lỗi font.
- [ ] **E2-T22 Tài liệu hướng dẫn người dùng tiếng Việt** cho ứng dụng Việc và
      các lệnh bot: bắt đầu nhanh, giao việc, kanban, bình luận, thông báo; có ảnh
      chụp màn hình.
  - AT-E2-42: Người mới làm theo tài liệu tự tạo dự án, giao việc, bình luận
    không cần hỏi thêm.
  - AT-E2-43: Lệnh "@Trợ lý trợ giúp" trả về hướng dẫn ngắn có link tài liệu.
- [ ] **E2-T21 🧑 Dùng thử nội bộ 1 tuần** và sửa lỗi (làm sau E2-T22).
  - AT-E2-41: Team quản lý ít nhất một dự án thật hoàn toàn bằng ứng dụng Việc.

### E3. Nhắc việc, việc lặp lại, tóm tắt sáng (tuần 14)

**Ảnh hưởng kiến trúc:** Nghiệp vụ B4, B5; Dữ liệu `reminders_sent`, `daily_summaries`,
`ai_usage`, `tasks.recurrence_rule`; Hệ thống `scheduler`, `ai`.

- [x] **E3-T01 Lớp AI và cài đặt AI của tổ chức** (ADR-016). `AIService` gọi
      API tương thích OpenAI hoặc Anthropic theo cấu hình chung của tổ chức;
      chế độ `off` | `local` | `cloud`; ghi `ai_usage` mỗi lần gọi. Trang "Cài
      đặt AI" trong ứng dụng Việc: Owner và Quản trị sửa, thành viên chỉ xem
      trạng thái; nút kiểm tra kết nối; `cloud` cần tick xác nhận khách đồng ý
      bằng văn bản (G4). Link từ Cài đặt tổ chức của Zulip.
  - AT-E3-01: `AI_MODE=off` → mọi tính năng AI tắt êm, bot nói rõ là đã tắt.
  - AT-E3-02: Test không bao giờ gọi API thật (mock), CI không cần API key.
  - AT-E3-03: Chế độ `cloud` mà thiếu key hoặc chưa tick xác nhận → không lưu
    được, báo lỗi rõ ràng.
  - AT-E3-03a: Nhà cung cấp lỗi hoặc quá thời gian → tính năng chạy như khi
    tắt AI, Agent không dừng.
  - AT-E3-03b: Thành viên thường không sửa được cài đặt AI; API key không bao
    giờ xuất hiện trong response hay log.
- [x] **E3-T02 Scheduler.** APScheduler, múi giờ `Asia/Ho_Chi_Minh`, chỉ một
      tiến trình chạy (Postgres advisory lock).
      Đã làm bằng vòng lặp 60 giây trong tiến trình `run` (như thông báo gộp
      E2-T18) thay cho APScheduler; chống gửi trùng bằng chỉ mục duy nhất của
      `reminders_sent`, giữ trong cùng transaction với lúc gửi, thay cho
      advisory lock.
  - AT-E3-04: Chạy hai tiến trình Agent → chỉ một tiến trình gửi nhắc.
- [x] **E3-T03 Nhắc bắt đầu và sắp hạn.** Sáng ngày bắt đầu và trước hạn 24 giờ
      (cấu hình được) DM người phụ trách.
  - AT-E3-05: Mỗi loại nhắc chỉ gửi một lần cho mỗi task kể cả khi khởi động
    lại.
- [x] **E3-T04 Báo quá hạn.** DM người phụ trách và trưởng nhóm (thành viên
      nhóm `truong-nhom`, quản lý dự án, hoặc người giao).
      Founder chọn (2026-12-07): chỉ người phụ trách và người giao, chưa dùng
      nhóm `truong-nhom`.
  - AT-E3-06: Task đã xong thì không nhắc.
- [x] **E3-T05 Việc lặp lại.** Hằng ngày/tuần/tháng; xong một lần thì tạo lần
      kế tiếp với checklist đặt lại.
  - AT-E3-07: Task "thứ 2 hằng tuần" hoàn thành → task mới có hạn thứ 2 kế
    tiếp, không tạo trùng.
- [x] **E3-T06 Tóm tắt sáng.** 8h sáng, mỗi channel được phép (G5) có tin hôm
      qua → tóm tắt kèm danh sách việc mới, việc xong, việc quá hạn.
  - AT-E3-08: Channel không có hoạt động → không đăng.
  - AT-E3-09: Chạy lại cùng ngày → không đăng trùng.
  - AT-E3-10: `AI_MODE=off` → đăng thống kê đơn giản thay vì tóm tắt AI.
- [ ] **E3-T07 🧑 Đánh giá tóm tắt** với team trong 5 ngày.
  - AT-E3-11: Ít nhất 4/5 ngày team đánh giá "đúng và đáng đọc".
- [x] **E3-T08 Hiểu câu nói tự do bằng AI.** Tin gửi Trợ lý không khớp lệnh nào
  thì AI chuyển thành thao tác (hoàn thành, mở lại, đổi hạn/bắt đầu, giao, ưu
  tiên, đổi tên, lặp lại, chuyển cột, tạo việc). `#số` luôn là mã việc. Bot nhắc
  lại ý hiểu và chỉ làm khi người gửi trả lời `đồng ý` (10 phút). AI tắt thì trả
  lời như cũ, kèm dòng "cần bật AI ở Cài đặt AI".

### E4. Giao diện chat kiểu Zalo, mức B (tuần 10–14, song song)

Tuân theo quy tắc frontend, CSS và kiểm thử giao diện của repo
(`.claude/rules/`), dùng skill `visual-test`.

- [x] **E4-T01 🧑 Duyệt mockup** (ADR-005): từ ngữ, thứ tự sidebar, vị trí tin
      nhắn riêng, vị trí nút "Việc".
  - AT-E4-01: Mockup được founder duyệt, ghi vào mục 9.
- [x] **E4-T02 Đổi từ ngữ tiếng Việt** (Channel → Nhóm, Topic → Chủ đề…) qua
      file dịch, không sửa chuỗi tiếng Anh gốc.
  - AT-E4-02: Đổi ngôn ngữ sang English → giao diện giữ nguyên như Zulip.
- [x] **E4-T03 Sắp xếp sidebar** đưa tin nhắn riêng và nhóm gần đây lên đầu (tùy
      chọn, mặc định bật cho tổ chức mới).
  - AT-E4-03: Tắt tùy chọn → về bố cục Zulip gốc.
  - AT-E4-04: Test node cho logic sắp xếp pass.
- [ ] **E4-T04 Kiểm thử giao diện.** Sáng/tối, desktop và 400px, tên dài.
  - AT-E4-05: Bộ ảnh chụp trước/sau đính kèm trong nhật ký.
- [ ] **E4-T05 🧑 Thử với 3 người chưa từng dùng Zulip.**
  - AT-E4-06: Cả 3 tự gửi tin, tạo nhóm, nhắn riêng, mở ứng dụng Việc không cần
    hướng dẫn.
- [ ] **E4-T06 Kiểm tra G6.** Rebase thử lên `upstream/main` mới nhất.
  - AT-E4-07: Xung đột giải quyết trong dưới 1 giờ; ghi số file conflict.

**Mốc A (tuần 15):** E0–E4 xong; team dùng chat và ứng dụng Việc hằng ngày 1
tuần.

### E5. AI tự phát hiện việc (tuần 15–16)

- [ ] **E5-T01 Bộ dữ liệu đánh giá.** ≥ 100 câu (đã ẩn danh), gắn nhãn có/không
      phải giao việc, người nhận, ngày bắt đầu, hạn, ưu tiên.
  - AT-E5-01: `nosa_agent/tests/data/task_detection.jsonl` ≥ 100 mẫu, ≥ 30% mẫu
    âm.
- [ ] **E5-T02 Bộ phát hiện.** Lọc rẻ (từ khóa, có @nhắc) trước, rồi mới gọi
      model nhỏ; kết quả có cấu trúc và độ tin cậy.
  - AT-E5-02: Recall ≥ 80%, precision ≥ 85% trên bộ đánh giá.
  - AT-E5-03: Tỉ lệ tin phải gọi AI ≤ 20%.
- [ ] **E5-T03 Hỏi xác nhận.** Task tạo ở trạng thái `pending_confirm`, bot hỏi
      với 👍/👎; hết hạn sau 24 giờ.
  - AT-E5-04: Không task nào hiện trên kanban khi chưa có 👍 (G3).
  - AT-E5-05: 👎 → `cancelled`, không hỏi lại câu đó.
- [ ] **E5-T04 Cấu hình channel bật phát hiện.**
  - AT-E5-06: Channel không bật → không gọi AI.

### E6. Cầu nối Zalo OA và Facebook Page (tuần 17–20)

**Phụ thuộc:** E0-T06 đã được duyệt.

- [ ] **E6-T01 🧑 Chính sách dữ liệu khách hàng cuối**: thời hạn lưu, ai được
      xem, thông báo quyền riêng tư trên OA/Page.
  - AT-E6-01: Ghi trong mục 9.
- [ ] **E6-T02 Webhook nhận tin.** HTTPS, xác thực chữ ký, idempotent theo
      `external_message_id`.
  - AT-E6-02: Sai chữ ký → 401, không ghi DB.
  - AT-E6-03: Gửi lặp → một bản ghi, một tin trong Zulip.
- [ ] **E6-T03 Đưa tin vào Zulip.** Channel `khach-hang`, mỗi khách một topic.
  - AT-E6-04: Tin khách vào Zulip ≤ 5 giây.
- [ ] **E6-T04 Soạn nháp và duyệt** bởi nhóm `cskh`.
  - AT-E6-05: Không tin nào ra ngoài khi `reply_drafts.status` chưa
    `approved` (G3).
  - AT-E6-06: Người ngoài nhóm `cskh` thả 👍 → không gửi.
- [ ] **E6-T05 Gửi ra ngoài** qua API Zalo OA / Messenger.
  - AT-E6-07: Messenger quá 24 giờ kể từ tin cuối của khách → chặn và báo lý do.
  - AT-E6-08: API lỗi → thử lại có giới hạn, báo nhân viên nếu thất bại.
- [ ] **E6-T06 Tạo task từ hội thoại khách.** Nút/lệnh tạo task từ một tin của
      khách, task có link về topic khách.
  - AT-E6-09: Task tạo từ hội thoại khách hiển thị nguồn "Zalo"/"Facebook".
- [ ] **E6-T07 Bảo mật token.**
  - AT-E6-10: `git grep` không thấy token; log không in token.

### E7. Tra cứu tài liệu nội bộ (tuần 21–22)

- [ ] **E7-T01 Chốt ADR-006.**
  - AT-E7-01: ADR-006 "Đã chốt" có lý do.
- [ ] **E7-T02 Nạp tài liệu** từ thư mục, channel chỉ định, và file đính kèm
      task (tùy chọn); PDF, DOCX, Markdown.
  - AT-E7-02: Nạp lại không trùng.
- [ ] **E7-T03 Trả lời có dẫn nguồn.** `@Trợ lý hỏi <câu hỏi>`.
  - AT-E7-03: 100% câu trả lời có link nguồn.
  - AT-E7-04: 30 câu hỏi không có trong tài liệu → "không tìm thấy" ≥ 27/30.
- [ ] **E7-T04 Phân quyền theo channel** (G8).
  - AT-E7-05: Người ngoài channel hỏi → không lộ nội dung.

**Mốc B (tuần 22):** E5, E6, E7 xong; demo đủ kịch bản bán hàng trong 15 phút.

### E8. Đóng gói thương mại, bảo mật, thử tải (tuần 20–25)

- [ ] **E8-T01 Bộ cài** Nosa Chat + Agent + ứng dụng Việc lên Ubuntu LTS sạch
      bằng một lệnh.
  - AT-E8-01: Cài trên máy ảo sạch dưới 1 ngày (mục tiêu dưới 2 giờ).
- [ ] **E8-T02 Chế độ AI nội bộ** (ADR-007).
  - AT-E8-02: Chặn Internet ra ngoài → mọi tính năng chạy với `AI_MODE=local`
    hoặc `off`; log mạng không có kết nối ra ngoài (G4).
- [ ] **E8-T03 🧑 App di động** (tài khoản Apple Developer, Google Play; fork
      app, đổi thương hiệu; mở ứng dụng Việc trong app).
  - AT-E8-03: Cài qua TestFlight / Internal testing, đăng nhập, mở được ứng dụng
    Việc.
- [ ] **E8-T04 Dịch vụ push riêng và quy trình cập nhật có rollback.**
  - AT-E8-04: Nhận push trên iOS và Android.
  - AT-E8-05: Cập nhật rồi rollback → dữ liệu nguyên vẹn (cả `nosa_agent`).
- [ ] **E8-T05 Giám sát và backup production.**
  - AT-E8-06: Tắt Agent → cảnh báo trong 5 phút. Restore thử thành công.
- [ ] **E8-T06 Hồ sơ bảo mật và pháp lý** (luồng dữ liệu từ mục 2.2, phân quyền,
      nhật ký truy cập, chính sách lưu trữ).
  - AT-E8-07: 🧑 Founder hoặc tư vấn pháp lý duyệt.

- [ ] **E8-T07 Rà soát bảo mật.** Kiểm tra phân quyền G8 trên mọi endpoint,
      upload file, webhook Zalo/FB, link đăng nhập một lần, CSRF, rò rỉ dữ liệu qua
      log và thông báo; quét phụ thuộc có lỗ hổng. Chạy skill `security-review`
      trên toàn bộ thay đổi so với `upstream/main`.
  - AT-E8-08: Không còn lỗi mức cao hoặc nghiêm trọng chưa xử lý.
  - AT-E8-09: Người dùng A không đọc, sửa, tải file hay nhận sự kiện realtime
    của task thuộc channel A không xem được (bộ test tự động riêng).
  - AT-E8-10: 🧑 Cân nhắc thuê kiểm thử xâm nhập độc lập trước khách ngân hàng,
    y tế.
- [ ] **E8-T08 Thử tải.** Kịch bản 500 người dùng, 50 dự án, 10.000 task,
      100 người mở kanban cùng lúc, trên cấu hình máy chủ khuyến nghị.
  - AT-E8-11: Mở kanban 500 thẻ ≤ 2 giây ở mức tải trên; realtime ≤ 2 giây.
  - AT-E8-12: Zulip không chậm đi quá 10% khi Agent chạy tải (kiểm chứng rủi ro
    dùng chung Postgres, ADR-002).
  - AT-E8-13: Ghi cấu hình máy chủ khuyến nghị theo số người dùng vào tài liệu
    bán hàng.
- [ ] **E8-T09 Kiểm tra giấy phép.** Liệt kê giấy phép mọi thư viện của
      `nosa_agent/` và ứng dụng Việc; loại thư viện không cho phép dùng thương mại
      hoặc bắt buộc công khai mã (ví dụ AGPL) nếu chưa có quyết định.
  - AT-E8-14: File `nosa_agent/THIRD_PARTY_LICENSES.md` đầy đủ; không còn giấy
    phép cần xử lý.
  - AT-E8-15: Giữ nguyên thông báo bản quyền Zulip (`LICENSE`, `NOTICE`) trong
    bản phát hành.

### E9. Thí điểm khách hàng (tuần 26–31)

- [ ] **E9-T01 🧑 Chọn 2–3 khách thí điểm** thuộc ngành mục tiêu.
- [ ] **E9-T02 Triển khai** bằng bộ cài E8, ghi lại mọi bước làm tay.
  - AT-E9-01: Mỗi bước làm tay thành một task cải tiến bộ cài.
- [ ] **E9-T03 Thu phản hồi** hằng tuần: lỗi / thiếu tính năng / ngoài phạm vi.
- [ ] **E9-T04 🧑 Chốt bảng giá và hợp đồng mẫu.**
  - AT-E9-02: Có bảng giá và hợp đồng mẫu được duyệt.

**Mốc C (tuần 31):** ít nhất 1 khách dùng hằng ngày sau 1 tháng.

---

## 6. Tính năng đề xuất bổ sung

Các tính năng sau được đề xuất để hoàn thiện quản lý công việc, so với mức khách
doanh nghiệp sẽ đòi hỏi khi so với Base, Lark, Trello.

**Đã đưa vào kế hoạch** (cần thiết cho bản đầu):

| Tính năng                                 | Lý do                                                          | Task    |
| ----------------------------------------- | -------------------------------------------------------------- | ------- |
| Người theo dõi task                       | Trưởng nhóm cần theo dõi mà không phải người phụ trách         | E2-T13  |
| Danh sách, lọc, tìm không dấu, lưu bộ lọc | Kanban không đủ khi có hàng trăm task                          | E2-T08  |
| Lịch và dòng thời gian                    | Đã có ngày bắt đầu và hạn thì phải xem được theo thời gian     | E2-T09  |
| "Việc của tôi" trên web                   | Màn hình mở đầu ngày của mỗi nhân viên                         | E2-T10  |
| Thông báo gộp                             | Tránh bot spam khi sửa nhiều                                   | E2-T18  |
| Giao diện điện thoại                      | Nhân viên hiện trường dùng điện thoại là chính                 | E2-T19  |
| Xuất Excel                                | Báo cáo cho cấp trên, yêu cầu phổ biến ở doanh nghiệp Việt Nam | E2-T20  |
| Chuyển mục checklist thành task con       | Việc lớn thường phát sinh việc nhỏ                             | E2-T14  |
| Việc lặp lại                              | Việc định kỳ (báo cáo tuần, kiểm kê) rất phổ biến              | E3-T05  |
| Tạo task từ hội thoại khách hàng          | Nối CSKH với quản lý việc                                      | E6-T06  |
| Khóa lạc quan khi sửa đồng thời           | Không mất dữ liệu khi nhiều người cùng sửa                     | ADR-012 |

**Danh sách chờ (backlog)**, xét lại ở mốc A, B, C; chỉ đưa vào khi có quyết
định ở mục 9:

| Mã    | Tính năng                                                           | Ghi chú                                  |
| ----- | ------------------------------------------------------------------- | ---------------------------------------- |
| BL-01 | Mẫu task / mẫu dự án                                                | Bảng `task_templates` đã dự trù          |
| BL-02 | Phụ thuộc giữa task (A chặn B)                                      | Cần cho dòng thời gian nâng cao          |
| BL-03 | Ghi nhận thời gian làm việc                                         | Khách tính công theo giờ                 |
| BL-04 | Trường tùy chỉnh (custom fields)                                    | Mỗi ngành cần trường riêng               |
| BL-05 | Báo cáo, dashboard theo dự án và người                              | Số việc xong, quá hạn, khối lượng        |
| BL-06 | Quy trình duyệt nhiều bước                                          | Ví dụ: đề xuất → trưởng phòng → giám đốc |
| BL-07 | Tự động hóa (khi thẻ vào cột X thì giao cho Y)                      |                                          |
| BL-08 | Nhập dữ liệu từ Trello, Excel                                       | Hỗ trợ khách chuyển đổi                  |
| BL-09 | Phân quyền chi tiết hơn channel (task riêng tư trong channel chung) | Sẽ phải sửa G8                           |

---

## 7. Chiến lược test

| Tầng                                     | Công cụ                                                                      | Chạy khi                                        |
| ---------------------------------------- | ---------------------------------------------------------------------------- | ----------------------------------------------- |
| Unit Agent (`domain`, parser, scheduler) | `pytest` (mock Zulip API, mock AI)                                           | Mỗi commit trong `nosa_agent/`                  |
| API ứng dụng Việc                        | `pytest` + client HTTP, DB Postgres thật                                     | Mỗi commit đụng `web_api`                       |
| Giao diện ứng dụng Việc                  | Test component + Playwright/Puppeteer end-to-end                             | Mỗi commit đụng `web_ui`                        |
| Tích hợp Agent ↔ Zulip                   | `pytest -m integration` với dev server và bot thật                           | Hết mỗi task E1, E2, E3, E5, E6                 |
| Tích hợp DB                              | Postgres thật, Alembic up/down                                               | Mỗi thay đổi migration                          |
| Lõi Zulip đã sửa                         | `./tools/lint`, `./tools/test-backend <module>`, `./tools/test-js-with-node` | Mỗi commit đụng `zerver/`, `web/`, `templates/` |
| Giao diện (ảnh chụp)                     | Skill `visual-test` (sáng/tối, desktop/400px)                                | Mỗi task E0, E2, E4                             |
| Đánh giá AI                              | Bộ dữ liệu cố định, ngưỡng ở AT                                              | Mỗi thay đổi prompt hoặc model                  |
| Bảo mật                                  | Skill `security-review`, quét phụ thuộc                                      | Hết E2, E6, và E8-T07                           |
| Thử tải                                  | Công cụ tải (chốt ở E8-T08)                                                  | E8-T08, trước mỗi khách lớn                     |
| Kiểm tra guardrail                       | `nosa_agent/scripts/check_guardrails.sh`                                     | Hết mỗi epic                                    |

**Bộ test hồi quy** = toàn bộ test của các epic đã xong. Không được tắt hoặc sửa
test cũ cho pass; nếu test cũ sai thì ghi lý do trong nhật ký.

**`check_guardrails.sh` kiểm tra tự động:**

- G1: `git diff upstream/main --stat -- zerver/models zerver/actions zerver/migrations`
  rỗng.
- G2: không có chuỗi kết nối tới DB `zulip` trong `nosa_agent/`.
- G3: AT-E5-04 và AT-E6-05 pass.
- G4: AT-E3-01 pass; mọi lời gọi mạng ra ngoài đi qua lớp `ai` hoặc `bridge`.
- G7: coverage `nosa_agent/` ≥ 90%.
- G8: AT-E2-04, AT-E2-07, AT-E2-25, AT-E2-29, AT-E8-09 pass.

---

## 8. Kiểm tra lệch mục tiêu (chạy hết mỗi epic)

Trả lời từng câu và ghi vào nhật ký. Một câu "không" = dừng, báo founder.

1. Epic vừa xong có phục vụ đúng định vị ở mục 1 không?
2. Có tính năng nào được thêm mà không có trong kế hoạch không? Nếu có, đã có
   quyết định ở mục 9 chưa?
3. Bốn bản kiến trúc ở mục 2 còn khớp với code thực tế không?
4. Có luồng dữ liệu ra ngoài mới nào chưa ghi trong mục 2.2 không?
5. G1–G8 đều đạt?
6. Lịch còn khớp với mốc A/B/C không? Nếu trễ quá 2 tuần, báo founder.

---

## 9. Quyết định của founder

| Ngày       | Chủ đề                                   | Quyết định                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       | Người quyết                                                                                                                                                                                                   |
| ---------- | ---------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 2026-12-07 | E3-T02 `[x]`, E3-T03 `[x]`, E3-T04 `[x]` | Nhắc việc (`e799d70aab`): tiến trình `run` kiểm mỗi 60 giây, nhắn riêng sáng ngày bắt đầu (8:00), trước hạn `NOSA_REMIND_BEFORE_DUE_HOURS` giờ (mặc định 24) và khi quá hạn; quá hạn gửi cả người giao. Mỗi người một tin gộp mỗi lần kiểm. Bảng `reminders_sent` (migration 0006) giữ trong cùng transaction với lúc gửi nên không gửi trùng khi khởi động lại hay chạy hai tiến trình (AT-E3-04, AT-E3-05); đổi hạn thì nhắc lại theo hạn mới; việc xong, nhóm người nhận không xem được, mức thông báo "Tắt" thì không nhắc (AT-E3-06); việc tạo sát hạn không nhắc "sắp đến hạn"; quá hạn hơn 7 ngày không nhắc. Dòng "Nhắc" trong chi tiết việc (`458dff5724`): đã nhắc / sẽ nhắc từng loại | 215 test Python + 12 test UI pass; ruff, mypy, tsc, Prettier pass; trên dev bot gửi thật tin quá hạn lúc 17:01 cho việc hạn 17:00, Zulip render đúng link và mention im lặng; ảnh chụp sáng 1280px, tối 400px |
| 2026-12-04 | Cách làm quản lý công việc               | Ứng dụng web riêng trong service Agent, không code vào lõi Zulip                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 | Founder                                                                                                                                                                                                       |
| 2026-12-04 | Cột kanban                               | Mặc định 4 cột, người dùng sửa được                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              | Founder                                                                                                                                                                                                       |
| 2026-12-04 | Chi tiết task                            | Có bình luận trao đổi trong task, ngày bắt đầu, ngày kết thúc                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    | Founder                                                                                                                                                                                                       |
| 2026-12-04 | Dự án                                    | Có dự án, độc lập với channel, không bắt buộc                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    | Founder                                                                                                                                                                                                       |
| 2026-12-04 | Lịch                                     | Chấp nhận dời mốc A sang tuần 12                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 | Founder                                                                                                                                                                                                       |
| 2026-12-04 | Tính năng bổ sung                        | Đồng ý để Claude đề xuất thêm tính năng cần thiết (mục 6)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        | Founder                                                                                                                                                                                                       |
| 2026-12-04 | Kanban vs General chat                   | Phương án (a): channel có bảng/dự án tự bật topic (ADR-013). Mặc định theo đề xuất, founder có thể đổi                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           | Founder (giao Claude bổ sung)                                                                                                                                                                                 |
| 2026-12-04 | Lịch E2                                  | Giữ đủ phạm vi E2, kéo dài thành 9 tuần; mốc A → tuần 15, B → 22, C → 31. Mặc định theo đề xuất, founder có thể đổi sang cắt phạm vi                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             | Founder (giao Claude bổ sung)                                                                                                                                                                                 |
| 2026-12-04 | Bổ sung                                  | Thêm rà soát bảo mật, thử tải, kiểm tra giấy phép, tài liệu người dùng; xử lý xác thực app di động (ADR-014)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     | Founder                                                                                                                                                                                                       |
| 2026-12-04 | Database                                 | Giữ DB riêng `nosa_agent` (ADR-002)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              | Founder                                                                                                                                                                                                       |
| 2026-12-04 | Ngôn ngữ                                 | Bổ sung Việt hóa đầy đủ và tiếng Việt mặc định (E0-T07 → T09)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    | Founder                                                                                                                                                                                                       |
| 2026-12-04 | E0-T01 Thương hiệu                       | Tên hiển thị: **Uway Chat**. Màu chủ đạo: **`#008253`**. Logo: bản đơn giản do Claude tạo (bong bóng chat `#008253`, chữ U trắng), thay được sau. Tên miền: để sau, chốt trước E8. Tên nội bộ dự án/code vẫn là `nosa` (`nosa_agent`, `docs/nosa/`)                                                                                                                                                                                                                                                                                                                                                                                                                                              | Founder                                                                                                                                                                                                       |
| 2026-12-05 | Thương hiệu trong giao diện English      | Chỉ đổi "Zulip" → "Uway Chat" trong bản dịch tiếng Việt; giao diện English giữ chữ gốc. Riêng logo và tiêu đề tab (chuỗi cứng) đổi cho mọi ngôn ngữ                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              | Founder                                                                                                                                                                                                       |
| 2026-12-05 | E0-T07 Bảng thuật ngữ                    | Duyệt `docs/nosa/glossary-vi.md` (AT-E0-11)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | Founder                                                                                                                                                                                                       |
| 2026-12-05 | E0-T08 Ngôn ngữ mặc định                 | Ưu tiên ngôn ngữ của tổ chức hơn ngôn ngữ trình duyệt cho người dùng mới và trang chưa đăng nhập. Ngoại lệ G1: sửa `zerver/lib/i18n.py` và `LocaleMiddleware`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    | Founder                                                                                                                                                                                                       |
| 2026-12-05 | ADR-004                                  | Code Agent ở `nosa_agent/` trong repo này                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        | Founder                                                                                                                                                                                                       |
| 2026-12-05 | ADR-005 / E4-T01 Mức giao diện           | Hướng A "gần Zalo" (mockup https://claude.ai/artifact/1ZiFTz68kwTtFRzp3wYWba). Mặc định Claude chọn, founder có thể đổi: giữ nút "Giao việc" trong ô soạn tin; "Kênh" → "Nhóm" trong bản tiếng Việt (E4-T02). Không có ở mức B: xem trước tin cuối trong danh sách, gọi thoại/video                                                                                                                                                                                                                                                                                                                                                                                                              | Founder                                                                                                                                                                                                       |
| 2026-12-05 | E4-T02 Từ ngữ                            | Kênh → "nhóm"; nhóm người dùng (user group) → "tổ" để không trùng nghĩa (chọn thay vì giữ "kênh")                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                | Founder                                                                                                                                                                                                       |
| 2026-12-05 | Thương hiệu trong mọi ngôn ngữ           | **Thay quyết định cũ** (English giữ chữ Zulip): đổi tuyệt đối mọi chữ "Zulip" → "Uway Chat" trong giao diện, cả tiếng Việt lẫn English, kể cả hộp thoại Giới thiệu và tên gói Cloud. Script `tools/nosa/apply-brand-name`, chạy sau mỗi lần đồng bộ bản dịch                                                                                                                                                                                                                                                                                                                                                                                                                                     | Founder                                                                                                                                                                                                       |
| 2026-12-05 | ADR-008                                  | Channel nhà, bình luận task qua topic, quyền xem task theo quyền channel                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         | Founder                                                                                                                                                                                                       |
| 2026-12-05 | ADR-010 Framework ứng dụng Việc          | React + Vite + TypeScript                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        | Founder                                                                                                                                                                                                       |
| 2026-12-05 | ADR-011 Xác thực ứng dụng Việc           | `web_api` gọi `/json/users/me` bằng cookie phiên ở mỗi request, không cache                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | Founder                                                                                                                                                                                                       |
| 2026-12-06 | Thứ tự E2                                | Ứng dụng web Việc làm và nối backend trước, dự án (E2-T05) làm sau; xem đầu mục E2                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               | Founder                                                                                                                                                                                                       |
| 2026-12-06 | Chuyển giữa chat và Việc                 | Bên chat chỉ giữ dòng "Việc" ở sidebar trái (ít sửa lõi Zulip); cặp tab Chat \| Việc chỉ có ở thanh trên của ứng dụng Việc                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       | Founder                                                                                                                                                                                                       |
| 2026-12-05 | ADR-014 App di động                      | Giai đoạn đầu ưu tiên web; xác thực trong app di động làm sau                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    | Founder                                                                                                                                                                                                       |
|            | E6-T01 Dữ liệu khách hàng cuối           |                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |                                                                                                                                                                                                               |

---

## 10. Nhật ký tiến độ

Mỗi phiên làm việc thêm một dòng mới lên đầu.

| Ngày       | Task                                | Kết quả                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              | Bằng chứng (lệnh, kết quả test, ảnh)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| ---------- | ----------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 2026-12-08 | E3-T05 `[x]`                        | Founder chọn: đặt lặp lại ở cả chat (`hằng ngày/tuần/tháng` cuối lệnh giao) và web (ô "Lặp lại" trong chi tiết việc). Xong việc thì tạo lần kế tiếp (cùng tiêu đề, mô tả, ưu tiên, người phụ trách), hạn dời đến lần lặp đầu tiên chưa qua; thẻ việc mới đăng trong chat. Phần "đặt lại checklist" chờ E2-T14 (chưa có checklist)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    | Test mới: phân tích lệnh (6), `next_occurrence` (6, gồm 31/1 → 28/2), domain (AT-E3-07 mở lại rồi xong không tạo trùng), bot đăng thẻ, web API; `scripts/test` 264 pytest + 17 vitest pass; lint pass. Chạy thật trên dev: #10 hạn 12/12 xong → #28 hạn 19/12, thẻ có "Lặp lại: Hằng tuần"; ảnh 1280px và 400px                                                                                                                                                                                                      |
| 2026-12-08 | E3-T06 `[x]`                        | Founder chọn: đăng ở mọi nhóm có bảng việc (bot đã ở trong nhóm, G5); AI tắt thì vẫn đăng thống kê kèm dòng "cần bật AI ở Cài đặt AI" (vô hiệu hóa, không ẩn). Từ 8h đến 12h mỗi sáng, chủ đề "Tóm tắt hằng ngày": trao đổi hôm qua (AI tóm tắt nếu bật), việc mới, việc xong, việc đang quá hạn. Bảng `daily_summaries` chống đăng trùng; nhóm bot không còn đọc được thì bỏ qua                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    | 10 test mới (AT-E3-08, 09, 10, AI lỗi, gửi lỗi thì thử lại, nhóm bot đã rời); `scripts/test` 245 pass; `scripts/lint` pass. Chạy thật trên dev với AI tắt: tin đăng trong #Kinh doanh hiển thị đúng (ảnh chụp)                                                                                                                                                                                                                                                                                                       |
| 2026-12-08 | E3-T01 `[x]`                        | `AIService` (kiểu OpenAI và Anthropic qua httpx), bảng `ai_usage` (migration 0007), cấu hình AI chung của tổ chức trong `agent_settings` thay biến `AI_MODE`, API key mã hóa bằng `NOSA_SECRET_KEY` (`setup-viec.sh` tự tạo, kể cả máy chủ đã cài). Trang "Cài đặt AI" trong ứng dụng Việc, link từ Cài đặt tổ chức của Zulip. **Vận hành:** máy chủ staging cần chạy lại `setup-viec.sh` (hoặc thêm `NOSA_SECRET_KEY`) và migrate trước khi lưu API key. Chưa có tính năng nào dùng AI; E3-T06 sẽ là tính năng đầu tiên                                                                                                                                                                                                                                                                                                                                                                                                                                                                             | `scripts/test`: 235 pytest + 16 vitest pass; `scripts/lint` pass; AT-E3-01, 02, 03, 03a, 03b có test tự động. Ảnh chụp dev: form admin sáng/tối, 400px, thành viên chỉ thấy trạng thái (PUT → 403), link trong Cài đặt tổ chức mở đúng trang; nút kiểm tra kết nối gọi OpenAI thật với key giả → "HTTP 401: Incorrect API key…"                                                                                                                                                                                      |
| 2026-12-07 | Sửa lỗi sau đợt thử giao việc       | Bot tự vào nhóm khi đăng thẻ việc và khi khởi động vào mọi nhóm có bảng (`eddbb3ab3a`): Zulip giao cho bot tin @nhắc nó ở nhóm nó chưa vào, nhưng không giao tin `xong`; nhóm riêng tư chưa mời bot thì bot vẫn tạo việc và nói ai cần thêm bot. Đổi cột trên bảng báo vào topic việc (`6dbb084cda`). Bot trả lời `trợ giúp`/`giúp` và mọi tin gửi cho nó mà nó không hiểu bằng danh sách lệnh, trong tin nhắn riêng nhiều người chỉ trả lời khi được @nhắc (`25269e1c70`, AT-E2-43 đạt). **Chưa làm:** AI (founder: chưa gắn); số việc vẫn dùng chung toàn hệ thống (chờ founder)                                                                                                                                                                                                                                                                                                                                                                                                                   | 202 test pass; ruff, mypy pass; kéo thả thẻ #8 sang "Đang làm" bằng chuột giả lập (Puppeteer, HTML5 drag) → API `/move` 200, tải lại giữ cột, topic chat nhận "➡️ … sang cột **Đang làm**"; gọi thật `subscribe_self` trên dev thành công. Chưa thử thật: bot tự vào nhóm công khai mới, nhóm riêng tư từ chối                                                                                                                                                                                                       |
| 2026-12-07 | E2-T13 `[x]`, E2-T18 `[x]`          | Người theo dõi (`80890182bd`): bảng `task_watchers`, người giao việc cho người khác tự theo dõi (migration áp cho việc cũ); ai xem được việc thì thêm/bỏ người theo dõi, chỉ người xem được nhóm (AT-E2-25); theo dõi không tăng version, không ghi lịch sử; dòng "Theo dõi" trong chi tiết việc. Thông báo (`227fbfb0e4`): domain ghi hàng đợi `notifications` trong cùng transaction khi đổi hạn, cột, người phụ trách, và khi có tin trong topic việc; tiến trình `run` gửi mỗi người một DM gộp 5 phút sau thay đổi cũ nhất (AT-E2-37), không báo thay đổi của chính mình (AT-E2-38), người phụ trách cũ được báo (AT-E2-26), người mới vẫn nhận DM "giao cho bạn" ngay. Nút "Thông báo" trong ứng dụng Việc: 3 mức (phụ trách hoặc theo dõi / chỉ phụ trách / tắt), bảng `user_settings`. Làm trên worktree `nosa/e2-finish` (từ `nosa/e8-agent`) vì một phiên khác đang dùng thư mục chính                                                                                                     | 194 test Python + 9 test UI pass; ruff, mypy, tsc, Prettier pass; ảnh chụp sáng 1280px, tối 400px (theo dõi, cài đặt thông báo); gửi thử 1 DM gộp thật trên dev, Zulip render đúng link topic, mention im lặng, link `/viec/`                                                                                                                                                                                                                                                                                        |
| 2026-12-07 | E2 bình luận, tệp, soạn thảo        | Kéo thẻ vào/ra cột Xong theo cùng quy tắc quyền như ✅ trong chat (`f2221387b6`). Lịch sử ghi tên Trợ lý thay vì "Ai đó" (`21ebe9ddfc`). Bình luận = tin trong topic của việc, gửi bằng phiên Zulip của người dùng; bot phát sự kiện `comment` qua SSE khi có tin mới trong topic việc (`f221588e57`). Tệp/ảnh đính kèm qua bình luận (nút ghim, dán ảnh, kéo thả), upload vào Zulip; mục "Ảnh & tệp" có ảnh thu nhỏ. Thanh công cụ Markdown + xem trước cho mô tả và bình luận (`339562050d`). **Còn thiếu:** ảnh không đặt được trong mô tả (Zulip chỉ cho mở file được link từ tin nhắn); sửa/xoá bình luận chỉ cập nhật sau tối đa 60 giây; channel không có Trợ lý thì bình luận mới chỉ cập nhật theo vòng 60 giây; HEIC chưa thử (AT-E2-31)                                                                                                                                                                                                                                                   | Dev: bình luận đậm + ảnh gửi dưới tên Nguyễn Nhật, ảnh hiện trong "Ảnh & tệp"; tin gửi từ chat bằng tài khoản khác hiện trong khung bình luận sau 865 ms (AT-E2-32); ảnh sáng/tối 1440px và 400px, không lỗi console. Hỏi Zulip mỗi 2 giây làm cạn kết nối Postgres của dev nên đổi sang sự kiện. `scripts/test`: 180 pytest + 6 vitest; `scripts/lint` sạch                                                                                                                                                         |
| 2026-12-07 | E2 nối chat ↔ Việc                  | Thay đổi trên web báo vào chat sau khi commit (`b8bc8e70e4`): việc mới có thẻ trong topic + DM người phụ trách; hoàn thành/mở lại báo trong topic (AT-E2-12); người phụ trách mới nhận DM; đổi tiêu đề đổi tên topic. Sửa lỗi API trả kết quả trước khi commit (trình duyệt và tác vụ báo chat có thể đọc dữ liệu cũ). Sửa lỗi Zulip gốc: mở "Quản lý bot" của bot không có chủ báo lỗi assert (`1dd9fa20ef`). Lệnh `nosa_rename_system_bots` đặt tên Thông báo / Chào mừng / Cổng email (`d3c8da8638`, đã chạy trên dev, chưa chạy trên VPS). **Còn thiếu:** thẻ việc trong chat giữ tiêu đề cũ khi đổi tiêu đề; người phụ trách cũ không nhận DM khi bị đổi (AT-E2-26); avatar Uway cho bot Thông báo                                                                                                                                                                                                                                                                                              | Dev (Puppeteer): tạo #16 trên web → thẻ của Trợ lý trong topic; chọn cột Xong → tin "đã hoàn thành"; đổi tiêu đề → topic đổi tên. Test commit trước response fail khi bỏ bản sửa. `scripts/test`: 177 pytest + 5 vitest; `scripts/lint` sạch; `tsc` của Zulip không chạy được (VM hết RAM khi run-dev đang chạy), các linter khác pass                                                                                                                                                                               |
| 2026-12-06 | E2 "Việc dùng được"                 | API (`577971c1e7`): danh sách bảng, bảng + cột, tạo việc, sửa trường (`PATCH`, chỉ trường gửi lên), chuyển thẻ có vị trí (thẻ khác chỉ đổi số thứ tự, không tăng version), giao người, lịch sử, việc của tôi, người dùng, thành viên bảng; trang `/viec/` chặn nhúng khung. Ứng dụng web (`dd1ee50df3`, `nosa_agent/web_ui`, React + Vite + TS): kanban kéo thả + Shift+mũi tên, danh sách sắp xếp, bộ lọc trong URL (người, ưu tiên, hạn, tìm không dấu), Việc của tôi theo nhóm hạn, khung chi tiết sửa trực tiếp + mô tả Markdown do Zulip render + lịch sử, sáng/tối theo trình duyệt, ≤ 700px có menu bảng. **Còn thiếu:** AT-E2-12 (kéo vào "Xong" chưa báo vào topic), việc tạo trên web chưa có thẻ trong chat, đổi tiêu đề chưa đổi topic; label, checklist, file, bình luận, người theo dõi, lưu bộ lọc chưa làm (theo thứ tự mới); AT-E2-14 (500 thẻ) chưa đo; giao diện chỉ có tiếng Việt; Agent chưa có quy trình deploy (E8)                                                           | AT-E2-06: người B thấy thẻ chuyển cột sau 257 ms (Puppeteer, 2 tài khoản dev); AT-E2-11: tải lại giữ cột; AT-E2-13: Shift+mũi tên chuyển cột, giữ focus; ảnh sáng/tối 1440px và 400px (kanban, danh sách, chi tiết, việc của tôi), không lỗi console; `scripts/test`: 170 pytest + 5 vitest pass; `scripts/lint` sạch                                                                                                                                                                                                |
| 2026-12-06 | Kế hoạch E2                         | Founder muốn xem được giao diện Việc sớm: đổi thứ tự E2 (đợt "Việc dùng được": E2-T06, T08, T10, T11, T13, T19 trước E2-T05). Đã làm E2-T03 (nút "Việc", commit `149c378b14`, chờ founder xem giao diện) và E2-T04 (SSE qua Postgres `NOTIFY`, commit `873d66f185`; AT-E2-07 đạt, AT-E2-06 thử bằng hai trình duyệt khi có kanban)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   | `nosa_agent/scripts/test`: 162 passed; `scripts/lint` sạch; `./tools/lint`, `./tools/test-js-with-node` pass                                                                                                                                                                                                                                                                                                                                                                                                         |
| 2026-12-06 | E4-T03 `[x]`                        | Cờ máy chủ `NOSA_SIDEBAR_RECENT_FIRST` (mặc định `True`, founder chọn thay cho cài đặt tổ chức để khỏi migration) gửi xuống web qua `page_params`. Khi bật: nhóm trong sidebar sắp theo tin mới nhất (`stream_topic_history`), cùng mốc thì A→Z; nhóm ghim, tắt thông báo, không hoạt động vẫn tách riêng như Zulip; có tin mới thì sắp lại ngay. "Chế độ xem" mặc định thu gọn thành một hàng icon (giống thanh lọc trong mockup) để "Tin nhắn riêng" lên đầu; ai đã tự mở/thu thì giữ lựa chọn. **Khác mockup:** không đổi chỗ "Chế độ xem" và "Tin nhắn riêng" vì hai khối nằm ở hai vùng cuộn khác nhau. Nhóm chưa tải tin nào xếp cuối theo A→Z                                                                                                                                                                                                                                                                                                                                                 | AT-E4-03: tắt cờ → `compare_function` và thu gọn về như Zulip (test node chạy với cờ tắt). AT-E4-04: test node "sort by latest message" pass. Ảnh: gửi tin vào "Kinh doanh" khi trang đang mở → nhóm nhảy từ cuối lên đầu không cần tải lại. `test-backend` test_home: 5 lỗi có sẵn từ đợt đổi thương hiệu (y hệt trước khi sửa)                                                                                                                                                                                     |
| 2026-12-06 | E4 khung giao diện                  | Founder thấy UI "chán": các đợt trước chỉ sửa danh sách tin và ô soạn tin, còn sidebar, thanh trên, màu nhấn vẫn của Zulip, có 3 màu nhấn lẫn nhau. `nosa_chat.css`: một màu chính xanh Zalo `#0068FF` thay tím Zulip; sidebar và thanh trên nền trắng; mục đang chọn nền xanh nhạt; badge chưa đọc tròn đỏ; tiêu đề sidebar chữ thường; font Be Vietnam Pro (`@fontsource/be-vietnam-pro`). Font rộng hơn Source Sans ~10% nên sidebar trái rộng thêm 10% và chữ trong sidebar 93% (founder chọn; không cắt tên). **Chưa làm:** link "Bản nháp" và nút mũi tên vẫn tím; avatar identicon; thanh điều hướng dọc của ADR-005                                                                                                                                                                                                                                                                                                                                                                          | Ảnh trước/sau 1440px sáng/tối và 420px; `tsc` pass; lint pass (gitlint báo tiêu đề dài của commit cũ 7a8341accb)                                                                                                                                                                                                                                                                                                                                                                                                     |
| 2026-12-05 | E4 bong bóng + ô soạn tin kiểu Zalo | Founder gửi ảnh khung chat Zalo làm chuẩn tối thiểu. Bong bóng: giãn 4px giữa tin cùng người, 12px khi đổi người (trước đè nhau 6px); tên người gửi chữ xám thường; @nhắc tên chữ xanh không nền; trích dẫn là hộp có vạch màu thương hiệu; nền xanh xám, bóng mờ. Ô soạn tin: hàng nút lên trên, hộp phẳng trắng, nút định dạng gom sau nút "Aa" (`compose_control_buttons.hbs` + handler trong `compose_setup.ts`, chuỗi mới "Formatting" → "Định dạng"). **Chưa làm:** cảm xúc đè mép bong bóng, nút thao tác bên cạnh bong bóng, nút 👍 gửi nhanh, trạng thái "Đã nhận", thanh tiêu đề có số thành viên                                                                                                                                                                                                                                                                                                                                                                                          | Ảnh 1280px/400px sáng/tối (đổi giao diện qua cài đặt thật); đo khoảng cách bằng `getBoundingClientRect`; Enter trên "Aa" mở được; `test-js-with-node` pass; lint pass trừ `tsc` (bị kill do VM thiếu RAM)                                                                                                                                                                                                                                                                                                            |
| 2026-12-05 | E4 khung tin kiểu Zalo              | Founder thấy giao diện "chưa thân thiện như Zalo". `nosa_chat.css`: thanh chủ đề thành viên ở giữa, đường kẻ ngày thành viên ngày; giờ gửi và nhãn "đã sửa/đã chuyển đi" xuống dòng cuối bong bóng, chữ thường (hết bị cắt "ĐÃ CH…"); tin Notification Bot thành dòng xám ở giữa (class `notification-bot-message` trong `single_message.hbs`); avatar tròn; tin đang chọn đánh dấu bằng viền bong bóng. **Chưa làm:** tin trạng thái của Trợ lý ("đã hoàn thành/mở lại việc này") vẫn là bong bóng vì giao diện chưa phân biệt được chúng với thẻ việc; ô soạn tin gom nút định dạng vào nút "Aa" (founder đã chọn, đợt sau)                                                                                                                                                                                                                                                                                                                                                                        | Ảnh 1280px/400px, sáng/tối: chủ đề, nhóm, bảng tin tổng hợp, tin nhắn riêng, tên chủ đề dài (không cuộn ngang), xem mã nguồn; `test-js-with-node` pass; lint pass                                                                                                                                                                                                                                                                                                                                                    |
| 2026-12-05 | E4 thương hiệu                      | `tools/nosa/apply-brand-name`: vi và en_GB đổi "Zulip" → "Uway Chat" trong bản dịch (en_GB: điền bản English đã đổi cho chuỗi chưa dịch hoặc `fuzzy`); English: sinh catalog `en` chỉ gồm chuỗi có chữ Zulip (284 chuỗi), `get_language_translation_data` hết bỏ qua `en` (ngoại lệ G1, cùng file với E0-T08). Chữ cứng không qua bản dịch: hộp thoại Giới thiệu, tên gói Cloud ở menu bánh răng, định dạng webhook bot. **Chưa đổi:** trang trợ giúp `/help` (tài liệu tiếng Anh của Zulip), trang lỗi cấu hình máy chủ chỉ quản trị viên thấy, dữ liệu mẫu của dev (nhóm "Zulip", tổ chức "Zulip Dev"). `makemessages` cũng ghi `locale/en` nên phải chạy lại script sau nó                                                                                                                                                                                                                                                                                                                        | Chạy 2 lần → 0 thay đổi; `msgfmt --check-format` OK cho vi, en, en_GB; quét chữ hiển thị của app ở English và tiếng Việt: 0 dòng có "Zulip"; trang đăng nhập English chỉ còn dữ liệu mẫu và chân trang công ty (chỉ hiện khi `corporate_enabled`, bản tự cài không có). `test-backend` test_i18n + test_home 50 OK; lint pass                                                                                                                                                                                        |
| 2026-12-05 | E4 bong bóng chat                   | `web/styles/nosa_chat.css` (nạp sau CSS của Zulip) + class `sent-by-me` trong `single_message.hbs`: tin thành bong bóng trên nền xám, tin của mình bên phải màu xanh, không lặp tên/avatar; màu nhắc tên chuyển vào bong bóng; khung chọn tin ôm bong bóng. Còn lại của hướng A: thanh chủ đề, ô soạn tin, thanh điều hướng xanh, sidebar (E4-T03)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   | Ảnh 1280px/400px, sáng/tối; đo `getBoundingClientRect`: nội dung và giờ gửi lệch 0px ở bong bóng đầu nhóm; `test-js-with-node` pass; lint pass (`tsc` bị kill do VM thiếu RAM, như E0)                                                                                                                                                                                                                                                                                                                               |
| 2026-12-05 | E4-T02 `[x]`                        | Script `tools/nosa/apply-vi-terms` (lớp ghi đè ADR-015): kênh → nhóm, nhóm người dùng → tổ (tổ con), "Group channels by folder" → "Xếp nhóm theo thư mục", default channel group → "bộ nhóm mặc định", giữ "tin nhắn nhóm riêng". Dựa trên msgid tiếng Anh, sửa tại chỗ dòng `msgstr` để giữ cách xuống dòng của Transifex; chạy lại sau mỗi lần đồng bộ bản dịch. Bot Trợ lý cũng nói "nhóm". Bảng thuật ngữ cập nhật. **Còn lại:** xem bằng mắt trên giao diện thật ở E4-T04 (webpack của `run-dev` đang treo, cần khởi động lại)                                                                                                                                                                                                                                                                                                                                                                                                                                                                  | Web 394 chuỗi, server 145 dòng; chạy lần 2 → 0 thay đổi (idempotent); 0 chuỗi còn "kênh" hoặc "nhóm người dùng"; rà các chuỗi lẫn nhóm/tổ. AT-E4-02: diff chỉ đụng `locale/vi`, chuỗi English không đổi. `msgfmt --check-format` OK, `compilemessages -l vi` OK, `./tools/lint` pass; Agent `scripts/test` 157 passed                                                                                                                                                                                                |
| 2026-12-05 | E4-T01 `[x]`                        | Mockup 5 khung (hiện tại, hướng A gần Zalo, hướng B gần Messenger, mỗi hướng desktop + điện thoại), ghi rõ phạm vi mức B. Founder chọn hướng A. Làm E4 trước E2-T03 theo yêu cầu founder                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             | AT-E4-01: quyết định ở mục 9; mockup https://claude.ai/artifact/1ZiFTz68kwTtFRzp3wYWba                                                                                                                                                                                                                                                                                                                                                                                                                               |
| 2026-12-05 | E2-T02 `[x]`                        | Gói `nosa_agent/web_api/` (FastAPI), lệnh `python -m nosa_agent web` (cổng `NOSA_VIEC_PORT`, mặc định 9999); `scripts/run-dev` chạy cả API. Endpoint: `me` (trả token CSRF), task của bảng (phân trang `offset`/`limit` ≤ 200), xem task, hoàn thành/mở lại. Lỗi một dạng `{code, msg}`; domain thêm `NotVisibleError` để task ở kênh không xem được trả 404. `openapi.json` cũng cần phiên; trang `/docs` của FastAPI tắt (tránh tải script từ CDN). `./tools/run-dev` chuyển `/viec/` sang cổng 9999 (sửa công cụ dev, ngoài phạm vi G1). **Ghi chú:** bot chưa báo vào topic khi hoàn thành từ web (làm ở E2-T06, AT-E2-12); `run-dev` đang chạy cần khởi động lại để có route `/viec/`                                                                                                                                                                                                                                                                                                           | AT-E2-03: test quét mọi endpoint trong OpenAPI + `openapi.json`, không cookie hoặc phiên hết hạn → 401. AT-E2-04: task ở kênh không xem được → 404 giống hệt task không tồn tại (xem, danh sách bảng, hoàn thành). CSRF: thiếu/sai token hoặc `Origin` khác → 403, dữ liệu không đổi. Chạy thật với phiên iago qua cổng 9999: `me` 200, task #1 200, task 9999 404, POST không CSRF 403, đăng xuất → 401 ngay (AT-E2-02); log không chứa cookie. `scripts/test` 157 passed; `scripts/lint` pass; `./tools/lint` pass |
| 2026-12-05 | E2-T01 `[x]`                        | Nhánh `nosa/e2` (từ `nosa/e1`). Spike trên dev bằng `curl`: `/json/users/me` chỉ trả danh tính trong body (không có header) nên bỏ `auth_request`; `web_api` tự gọi `/json/users/me` mỗi request, không cache. Cookie CSRF của Zulip là `HttpOnly` → trang `/viec/` nhận token do `web_api` nhúng vào, dùng cho cả API Việc và `/json/user_uploads`. Phát hiện cho E2-T15: file chưa được nhắc trong tin nhắn chỉ người upload mở được → đính kèm task phải gửi thành tin trong topic của task. Founder chốt ADR-010 (React + Vite + TS), ADR-011; ADR-014 hoãn (web trước). Ghi chú bảo mật: `docs/nosa/viec-auth.md`                                                                                                                                                                                                                                                                                                                                                                               | AT-E2-01: ADR-010, ADR-011 "Đã chốt", ghi chú CSRF/cookie/đăng xuất trong `docs/nosa/viec-auth.md`. AT-E2-02: đăng xuất → `/json/users/me` 401 ngay lần gọi kế tiếp (test tự động ở E2-T02 khi có `web_api`). Upload có `X-CSRFToken` → 200; không có → `CSRF_FAILED`. AT-E2-02b: hoãn theo founder                                                                                                                                                                                                                  |
| 2026-12-05 | E1 xong                             | Hết epic E1. Thử thật trên dev: giao một việc mất **3,4 giây** (mục tiêu dưới 15 giây). G6: rebase thử `nosa/e1` lên `upstream/main` → chỉ 1 xung đột đã biết từ E0 (`test_signup` số truy vấn), không xung đột mới; nhánh thử đã xóa. Kiểm tra lệch mục tiêu (mục 8): (1) có, giao và theo dõi việc ngay trong chat, dữ liệu ở DB riêng của khách; (2) không có tính năng ngoài kế hoạch; quyết định Claude tự chọn cần founder xem lại: giờ mặc định (hạn 17:00, bắt đầu 08:00), quyền hoàn thành việc (người phụ trách, người giao, điều hành viên), bot trả lời theo ngôn ngữ tổ chức; (3) có, đã cập nhật mục 2; (4) không có luồng dữ liệu ra ngoài mới; (5) đạt: G1 chỉ thêm 2 dòng loại trừ trong công cụ lint của Zulip, G2 Agent chỉ dùng REST/Event API và DB riêng, G3 bot chỉ tạo việc khi có lệnh rõ ràng, G4 `AI_MODE` mặc định `off`, G5 lọc tin riêng + chạy thật, G7 148 test, G8 kiểm tra quyền xem kênh ở mọi thao tác; (6) có, sớm hơn lịch                                     | —                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| 2026-12-05 | E1-T10 `[x]`                        | `scripts/run-dev` (chạy cùng `./tools/run-dev`), `scripts/backup.sh`, `scripts/restore.sh`, `scripts/test_backup.sh`; README thêm cách chạy, dùng bot, sao lưu, log                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  | AT-E1-21: `test_backup.sh` PASS, 20 dòng giống hệt sau khi khôi phục sang DB trống. AT-E1-22: test chạy mọi luồng bot ở mức INFO, log không chứa nội dung, tiêu đề, tên người. `run-dev` khởi động và đăng ký queue; shellcheck sạch; `scripts/test` 148 passed                                                                                                                                                                                                                                                      |
| 2026-12-05 | E1-T09 `[x]`                        | Đổi tên/chuyển cả chủ đề việc → việc cập nhật `topic_name`, `home_stream_id` (có lịch sử). Kênh lưu trữ → bảng chỉ đọc (migration `0003`, `boards.archived_at`), gõ `xong` được giải thích; mở lại kênh → bỏ chỉ đọc; lệnh tải bù sau khi kênh đã lưu trữ → không tạo việc. Thẻ việc bị xóa → bỏ liên kết. Đổi tên kênh → làm mới tên trong link. Người dùng bị vô hiệu hóa: chặn khi giao (E1-T06), việc cũ giữ nguyên (báo trưởng nhóm ở E3). **Hạn chế đã biết:** sự kiện đổi tên chủ đề/lưu trữ kênh xảy ra khi Agent tắt bị bỏ lỡ (tải bù chỉ lấy tin nhắn); cần đối soát định kỳ, ghi cho E8. Chạy thật phát hiện và sửa: thiếu trường bắt buộc `notification_settings_null` khiến đăng ký queue thất bại                                                                                                                                                                                                                                                                                      | AT-E1-19: test và chạy thật (đổi tên chủ đề #2 → task cập nhật). AT-E1-20: test và chạy thật (lưu trữ kênh tạm → bảng của việc #4 chỉ đọc). `scripts/test` 147 passed; lint pass                                                                                                                                                                                                                                                                                                                                     |
| 2026-12-05 | E1-T08 `[x]`                        | Thả ✅/✔️ vào thẻ việc hoặc gõ `xong` (`đã xong`, `xong rồi`, `done`) trong chủ đề việc → hoàn thành; gỡ ✅ trong 5 phút → mở lại về cột trước đó; bot xác nhận trong chủ đề. **Quyền hoàn thành/mở lại (Claude chọn mặc định, founder có thể đổi):** người phụ trách, người giao, điều hành viên trở lên. Migration `0002` thêm `tasks.card_message_id`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             | AT-E1-17: người trong kênh nhưng không có quyền thả ✅ → không đổi, bot im lặng. AT-E1-18: gỡ ✅ sau 4 phút → về "Đang làm"; sau 6 phút → giữ "Xong". Chạy thật: hamlet thả ✅ vào thẻ #2 → hoàn thành; gỡ → mở lại "Cần làm". `scripts/test` 139 passed; lint pass                                                                                                                                                                                                                                                  |
| 2026-12-05 | E1-T07 `[x]`                        | `TaskService.open_tasks_assigned_to` (sắp theo hạn, không hạn để cuối, rồi ưu tiên; bỏ việc ở kênh người dùng không còn xem được), `parse_my_tasks` (`việc của tôi [trang] [N]`, có/không dấu), bot trả lời bằng DM kể cả khi hỏi trong kênh, đánh dấu quá hạn. **Link ứng dụng Việc thêm ở E2** (chưa có ứng dụng)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  | AT-E1-15: chỉ việc của người hỏi. AT-E1-16: 45 việc → 3 trang × 20, có hướng dẫn trang sau, dưới 10.000 ký tự. Chạy thật: hamlet nhắn "việc của tôi" → thấy #1 kèm hạn và ưu tiên. `scripts/test` 126 passed; lint pass                                                                                                                                                                                                                                                                                              |
| 2026-12-05 | E1-T06 `[x]`                        | `bot.py` (xử lý lệnh, tìm người nhận theo @nhắc, đăng thẻ việc vào chủ đề `#<mã> <tiêu đề>`, trả lời tại chỗ, DM người nhận), `access.py` (quyền xem kênh từ Zulip API, cache 30 giây), `messages.py` (vi/en, ngày `dd/mm/yyyy HH:MM`). Domain tự đặt tên chủ đề và báo việc mới tạo hay đã có. Kênh chỉ trò chuyện chung → bot bật chủ đề (ADR-013), thiếu quyền thì báo; hướng dẫn cấp quyền trong `docs/nosa/org-setup.md`. Giao việc trong DM → bot hướng dẫn giao trong kênh. **Giới hạn AT-E0-18:** Zulip API không cho bot đọc ngôn ngữ của người khác, nên bot trả lời theo ngôn ngữ mặc định của tổ chức                                                                                                                                                                                                                                                                                                                                                                                    | AT-E1-13: gửi lại cùng sự kiện → 1 việc, không đăng lại. AT-E1-14: người nhận bị vô hiệu hóa / không xem được kênh / không tồn tại / trùng tên → trả lời, không tạo việc. Chạy thật trên dev: iago giao việc cho King Hamlet trong Verona → thẻ việc #1, trả lời tại chỗ và DM tới hamlet sau **3,4 giây**; log không chứa nội dung tin. `scripts/test` 113 passed; lint pass                                                                                                                                        |
| 2026-12-05 | E1-T05 `[x]`                        | `nosa_agent/commands.py`: `parse_assign` (có dấu/không dấu, viết tắt hn/t2…t7/cn, `dd/mm[/yyyy]`, giờ 17h/17h30/17:30, ngày và giờ theo thứ tự bất kỳ, `!khẩn`/`!gấp`/`!cao`), `strip_bot_mention`, `render_error` (vi/en). Quy tắc trong docstring: hạn mặc định 17:00, bắt đầu 08:00; thứ = lần gần nhất còn ở tương lai; `dd/mm` đã qua → năm sau; mệnh đề "từ/hạn" chỉ tính khi đứng cuối và theo sau là thời điểm hợp lệ                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        | AT-E1-10: bảng 36 câu mẫu đúng người nhận, nội dung, bắt đầu, hạn, ưu tiên. AT-E1-11: "hạn thứ 6" lúc 18h thứ 6 → thứ 6 tuần sau. AT-E1-12: 9 câu sai → `CommandError`, không tạo việc. AT-E0-18 (phần thông báo lỗi): trả lời tiếng Việt hoặc English theo ngôn ngữ người dùng. `scripts/test` 99 passed; lint pass                                                                                                                                                                                                 |
| 2026-12-05 | E1-T04 `[x]`                        | `zulip_api.py` (httpx), `listener.py` (đăng ký queue, hết hạn → đăng ký lại và tải bù tin sau tin cuối đã xử lý, lưu ở `agent_settings`; lỗi mạng chờ tăng dần; lỗi bộ xử lý ghi log không kèm nội dung rồi bỏ qua; lọc tin riêng không có bot). Lệnh `python -m nosa_agent migrate                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  | run`. Tạo bot "Trợ lý" trên dev (`tro-ly-bot@zulipdev.com`, id 29, trong kênh Verona); hướng dẫn trong `nosa_agent/README.md`. AT-E0-18 (bot trả lời theo ngôn ngữ người dùng) làm cùng E1-T05/T06 khi bot bắt đầu trả lời                                                                                                                                                                                                                                                                                           | AT-E1-08: test giả lập queue hết hạn → đăng ký lại, xử lý đủ tin 10–13; chạy thật: tắt Agent, gửi tin 117, 118, bật lại → tải bù cả hai, checkpoint 118. AT-E1-09: test lọc tin riêng; chạy thật: tin riêng iago → hamlet (116) không tới bot (checkpoint dừng ở 115). `scripts/test` 38 passed; lint pass |
| 2026-12-05 | E1-T03 `[x]`                        | `nosa_agent/domain.py`: `TaskService` (tạo, đổi cột, đổi người phụ trách, hoàn thành, mở lại về cột trước đó; tạo bảng kênh với 4 cột mặc định). Quyền xem kênh lấy qua `AccessChecker` truyền vào (listener E1-T04 sẽ nối với Zulip API). Tạo lại với cùng `source_message_id` trả về task cũ                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       | AT-E1-05: mỗi field đổi → đúng 1 `task_events` có old/new; giá trị không đổi → không ghi, không tăng version. AT-E1-06: version cũ → `VersionConflictError`, dữ liệu và lịch sử không đổi. AT-E1-07: test quét AST, chỉ `domain` import `Task`/`TaskEvent`; đã thử thêm file vi phạm → test fail. Người phụ trách không xem được kênh → từ chối (AT-E1-14 phần domain). `scripts/test` 30 passed; lint pass                                                                                                          |
| 2026-12-05 | E1-T02 `[x]`                        | SQLAlchemy 2 + Alembic (psycopg 3). Migration `0001` tạo `boards`, `board_columns`, `tasks` (đủ cột mục 2.2), `task_events`, `agent_settings`. `boards.project_id` chưa có khóa ngoại (bảng `projects` thuộc E2, thêm khóa ngoại ở migration E2). `tasks.number` duy nhất toàn cài đặt; `source_message_id` duy nhất. `task_events` chỉ thêm, chặn sửa/xóa/truncate bằng trigger. DB test `nosa_agent_test` do `scripts/test` tạo                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    | AT-E1-03: test upgrade → downgrade (chỉ còn `alembic_version`) → upgrade. AT-E1-04: test từ chối status/priority sai, bảng không chủ hoặc hai chủ, `start_at > due_at`, `version = 0`. Test model khớp migration (`compare_metadata` rỗng). `scripts/test` 16 passed; `scripts/lint` pass                                                                                                                                                                                                                            |
| 2026-12-05 | E1-T01 `[x]`                        | Nhánh `nosa/e1` (từ `nosa/e0`). Khung `nosa_agent/`: project Python riêng (uv, `src/nosa_agent`), cấu hình từ biến môi trường (báo mọi lỗi một lần, `repr` ẩn secret), logging, `scripts/test`, `scripts/lint` (ruff, `mypy --strict`, shellcheck). `./tools/lint` và `./tools/run-mypy` của Zulip bỏ qua `nosa_agent/`. Thêm biến `ZULIP_SITE`, `ZULIP_BOT_*`, `AI_MODE`, `NOSA_AGENT_LOG_LEVEL` vào `.env.example`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 | AT-E1-01: `scripts/test` 5 passed, `scripts/lint` (gồm `mypy --strict`) pass. AT-E1-02: test chạy `python -m nosa_agent` không có biến → mã thoát 2, liệt kê biến thiếu. Chạy thật với đủ biến: log khởi động không chứa secret                                                                                                                                                                                                                                                                                      |
| 2026-12-05 | E0 xong (trừ E0-T06 🧑)             | Hết epic E0. E0-T06 còn `[~]`: founder nộp hồ sơ Zalo/Meta trước E6-T03. Kiểm tra G6: thêm remote `upstream`, rebase thử `nosa/e0` lên `upstream/main` (28 commit mới): 1 xung đột ở số truy vấn trong `test_signup.test_register` (upstream 99→100, E0-T08 +2 → 102), xử lý dưới 5 phút; nhánh thử đã xóa, `nosa/e0` chưa rebase. Sửa vị trí 3 dòng nhật ký bị chèn nhầm vào mục 2. Kiểm tra lệch mục tiêu (mục 8): (1) có, nền Việt hóa và thương hiệu riêng cho bản tự cài; (2) không có tính năng ngoài kế hoạch, việc phát sinh (siết quyền DB `zulip`, logo màn hình tải, `docs/nosa/org-setup.md`) nằm trong phạm vi task; ngoại lệ G1 của E0-T08 có ở mục 9; (3) có; (4) không có luồng dữ liệu ra ngoài mới; (5) đạt: G1 chỉ sửa lõi trong phạm vi thương hiệu và ngoại lệ đã duyệt, G2 đã siết thêm, G6 đã thử, G7: form tạo channel (E0-T04) kiểm tra bằng puppeteer thủ công vì không có khung test tự động cho form; G3/G4/G5/G8 chưa áp dụng; (6) có, E0 xong tuần 1, sớm hơn kế hoạch | Trên nhánh rebase thử: `test-backend` test_i18n, LoginTest, UserSignUpTest: 97 OK                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| 2026-12-05 | E0-T09 `[x]`                        | Không sửa code: giờ 24h đặt qua cài đặt mặc định người dùng của tổ chức; ngày tháng theo ngôn ngữ người dùng (tiếng Việt: ngày trước tháng, "5 thg 12, 2026"); múi giờ lấy từ trình duyệt khi đăng ký. Viết `docs/nosa/org-setup.md` (lệnh cấu hình tổ chức khi triển khai, đã chạy thử 2 lần). **Chuyển sang E2:** lịch tuần bắt đầu thứ 2 và định dạng `dd/mm/yyyy` trong ứng dụng Việc (bộ chọn ngày hẹn giờ gửi tin của Zulip vẫn bắt đầu Chủ nhật). Phát hiện thêm logo Zulip ở màn hình tải app → đã thay (D13)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                | Người dùng mới: `twenty_four_hour_time=True`, `timezone=Asia/Ho_Chi_Minh`; giao diện vi: giờ tin nhắn "07:55", ngày "Hôm nay"; ảnh màn hình tải app có logo Uway Chat                                                                                                                                                                                                                                                                                                                                                |
| 2026-12-05 | E0-T08 `[x]`                        | Người dùng mới nhận ngôn ngữ tổ chức; trang chưa đăng nhập dùng ngôn ngữ tổ chức khi chưa có cookie ngôn ngữ (bỏ qua `/api/`, `/json/`). Khi triển khai: đặt `default_language = vi` cho tổ chức (realm dev đã đặt). AT-E0-18 (bot trả lời theo ngôn ngữ người dùng) chuyển sang E1-T04 vì bot chưa có                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               | Trình duyệt `Accept-Language: en`: trang đăng nhập `lang=vi`, đăng ký người dùng mới → app `lang=vi`, email chào mừng tiêu đề tiếng Việt (AT-E0-16); PATCH sang `en` → `lang=en`, giữ sau 2 lần tải lại (AT-E0-17). `test-backend --coverage` test_i18n + test_signup 166 OK, coverage đủ; lint pass                                                                                                                                                                                                                 |
| 2026-12-05 | E0-T07 `[x]`                        | Founder duyệt bảng thuật ngữ (AT-E0-11). Rà 565 chuỗi web cũ, sửa 155 (sai nghĩa, lệch thuật ngữ, lỗi chính tả, thiếu nhánh số nhiều). Web 2.319/2.335 dịch (16 còn lại giữ nguyên hợp lệ), server 1.487/1.496 (9 còn lại giữ nguyên hợp lệ)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         | AT-E0-11: mục 9. AT-E0-12/13: đếm chuỗi = msgid sau khi dịch; ảnh trang đăng nhập, menu, cài đặt toàn tiếng Việt. AT-E0-14: kiểm tra biến/thẻ tự động 0 lỗi, `msgfmt --check-format` OK, `compilemessages` OK, lint pass. AT-E0-15: đo tràn chữ 9 màn hình, 0 phần tử                                                                                                                                                                                                                                                |
| 2026-12-05 | E0-T07 `[~]`                        | AT-E0-15: không có nút/menu/nhãn bị tràn chữ ở giao diện tiếng Việt (Hộp thư, Cài đặt cá nhân, Cài đặt tổ chức, Kênh, menu bánh răng; 1280px và 400px). Sửa 44 chuỗi web dịch sai/lệch bảng thuật ngữ thấy trên menu chính. Còn lại: AT-E0-11 founder duyệt bảng thuật ngữ; rà toàn bộ phần còn lại của ~520 chuỗi cũ                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                | Script đo `scrollWidth > clientWidth` trên 9 màn hình: 0 phần tử; ảnh chụp kiểm tra bằng mắt; lint pass                                                                                                                                                                                                                                                                                                                                                                                                              |
| 2026-12-05 | E0-T07 `[~]`                        | Dịch 404 chuỗi server có msgstr = msgid tiếng Anh (359 + 45 chuỗi bị che bởi bước đổi thương hiệu). Còn lại 9 chuỗi server, 16 web giữ nguyên hợp lệ (tên riêng, Email, Token…). Còn lại của task: AT-E0-11 founder duyệt bảng thuật ngữ; AT-E0-15 kiểm tra tràn chữ; rà chất lượng ~520 chuỗi dịch từ trước                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         | `msgfmt --check-format` OK; kiểm tra biến/thẻ HTML giữ nguyên cho mọi chuỗi; `compilemessages -l vi` OK; lint pass; ảnh trang đăng nhập vi 400px toàn tiếng Việt                                                                                                                                                                                                                                                                                                                                                     |
| 2026-12-05 | E0-T06 `[~]`                        | Theo founder: chuẩn bị sẵn cấu hình để điền sau. Thêm `nosa_agent/.env.example` (Zalo OA, Meta, DB), `.gitignore` cho `nosa_agent/.env`, hướng dẫn `docs/nosa/zalo-meta-setup.md`. Hồ sơ nộp trước E6-T03                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            | `git check-ignore nosa_agent/.env` OK                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| 2026-12-05 | E0-T05 `[x]`                        | Thêm `nosa_agent/scripts/create_db.sh` (idempotent, giới hạn kết nối 20, không superuser/createdb/createrole, mật khẩu qua stdin) và `test_create_db.sh`. Phát hiện PostgreSQL 14 mặc định cho mọi role kết nối DB `zulip` và tạo bảng trong schema `public` → script thu hồi CONNECT/TEMP của PUBLIC trên DB `zulip` và CREATE trên `public`. **Cần nhớ ở E8:** bộ cài production phải chạy script này                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              | `test_create_db.sh`: PASS (chạy 2 lần OK, không kết nối được `zulip`, permission denied trên 121/121 bảng, không tạo được bảng); Zulip dev vẫn đăng nhập được (200), `test_home` 41 OK; lint + shellcheck pass                                                                                                                                                                                                                                                                                                       |
| 2026-12-05 | E0-T04 `[x]`                        | Form tạo channel mặc định `empty_topic_only` cho người có quyền đặt chính sách topic; người không có quyền giữ mặc định tổ chức. Bước 1 (tổ chức `allow_empty_topic`) là cài đặt lúc triển khai, realm dev đã là giá trị này. Lưu ý vận hành: thành viên chỉ được chọn chế độ này nếu nằm trong `can_set_topics_policy_group` của tổ chức. Phát hiện môi trường dev: webpack không thấy file sửa từ macOS qua mount Colima; phải `touch` file bên trong VM để build lại                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              | AT-E0-06: tạo channel qua UI (iago) → policy `empty_topic_only`, gửi tin không topic thành công, có topic bị từ chối. AT-E0-07: PATCH sang `inherit` thành công. Form mặc định đúng cho iago và hamlet. `test-js-with-node` pass; lint pass; `run-tsc` không chạy được (VM thiếu RAM)                                                                                                                                                                                                                                |
| 2026-12-05 | E0-T03 `[x]`                        | Đổi tên người gửi email mặc định "Zulip" → "Uway Chat". Ảnh email log: logo Uway Chat. Giữ chữ Zulip trong chuỗi English theo quyết định founder (mục 9). Ghi chú: logo hộp thoại About cần khởi động lại `run-dev` để webpack nạp file mới (file nguồn đã đổi)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | `test-backend` test_invite, test_message_notification_emails, test_email_notifications, test_send_email, test_signup: 354 OK; `lint --skip gitlint,tsc` pass                                                                                                                                                                                                                                                                                                                                                         |
| 2026-12-05 | E0-T03 `[~]`                        | Đổi đuôi tiêu đề trang "\| Zulip" → "\| Uway Chat" ở 50 template (trừ corporate/development) và tiêu đề tab trong app (`narrow_title.ts`); sửa test tương ứng. Còn lại: ảnh chụp email mẫu (AT-E0-04), xác nhận logo hộp thoại About sau khi khởi động lại `run-dev` (webpack đang giữ bản cũ)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       | `test-js-with-node` pass; `test-backend` test_email_change, test_templates, test_signup, test_home: 223 OK; `lint --skip gitlint,tsc` pass; **`run-tsc` chưa chạy được: bị kill do VM thiếu RAM (~6 GB)**                                                                                                                                                                                                                                                                                                            |
| 2026-12-04 | E0-T03 `[~]`                        | Đã thay logo, favicon, icon, logo email (commit `287981df02`); trang đăng nhập dùng `CUSTOM_LOGO_URL`. Đổi "Zulip" → "Uway Chat" trong bản dịch vi: web 43 chuỗi, server 218 dòng (giữ Zulip Cloud, Zulip Server, Botserver, API Zulip, cộng đồng/phát triển Zulip, app tải về). **Phát hiện E0-T07:** 358 chuỗi server có msgstr = msgid tiếng Anh (354 có sẵn từ upstream), web 16; con số "server 100%" trước đó chỉ đếm chuỗi không trống                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        | `msgfmt --check-format` OK; `./tools/lint --skip gitlint` pass; ảnh trang đăng nhập vi 400px hiện logo và "Uway Chat"                                                                                                                                                                                                                                                                                                                                                                                                |
| 2026-12-04 | E0-T01 `[x]`                        | Tạo logo `static/images/nosa/uway-icon.svg` + PNG 16/32/48/128/180/192/512. Tên miền dời sang E8 theo founder                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        | AT-E0-01: file logo có trong `static/images/nosa/`, màu ghi ở mục 9; `rsvg-convert` render, xem ảnh 512px và 32px rõ                                                                                                                                                                                                                                                                                                                                                                                                 |
| 2026-12-04 | E0-T01 `[~]`                        | Founder chốt tên hiển thị Uway Chat, màu `#008253` (mục 9). Chờ logo, tên miền                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       | Mục 9                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| 2026-12-04 | E0-T02 `[x]`                        | Tạo `docs/nosa/branding-inventory.md`: 12 nhóm Đổi, 8 nhóm Giữ (có lý do), 7 nhóm Để sau; đề xuất đổi chữ qua lớp ghi đè bản dịch (ADR-015). E0-T01 `[!]` chờ founder                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                | `git grep -il zulip` theo thư mục; đếm chuỗi dịch có "Zulip": web 60/2.335, server 99/1.498                                                                                                                                                                                                                                                                                                                                                                                                                          |
| 2026-12-04 | E0-T07 `[~]`                        | Dịch toàn bộ chuỗi còn thiếu và sửa thuật ngữ sai ("Stream" → "kênh"): web 2.318/2.335 (17 chuỗi còn lại là tên riêng/biến, giữ nguyên đúng), server 100%. Bảng thuật ngữ `docs/nosa/glossary-vi.md` (chờ founder duyệt, AT-E0-11). Còn lại: rà chất lượng ~520 chuỗi đã dịch từ trước, kiểm tra tràn chữ (AT-E0-15)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 | `msgfmt --check-format` OK; kiểm tra biến/thẻ tự động 0 lỗi; `compilemessages` → vi 100%; trang `/login/` hiển thị tiếng Việt                                                                                                                                                                                                                                                                                                                                                                                        |
| 2026-12-04 | —                                   | Thêm Việt hóa: E0-T07 mở rộng, E0-T08, E0-T09, ADR-015                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               | File này                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| 2026-12-04 | —                                   | Rà soát kế hoạch: thêm ADR-013, ADR-014, E2-T05a, E2-T22, E8-T07 → T09; dời mốc A/B/C sang tuần 15/22/31                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             | File này                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| 2026-12-04 | —                                   | Thêm epic E2 ứng dụng Việc, đánh số lại epic, thêm G8, ADR-008 → 012, mục 6                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          | File này                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| 2026-12-04 | —                                   | Tạo kế hoạch                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         | File này                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
