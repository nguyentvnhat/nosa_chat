# Ứng dụng Việc: xác thực và upload (spike E2-T01)

Kết quả spike E2-T01, làm căn cứ cho ADR-010, ADR-011, ADR-014 trong
`NOSA_PLAN.md`. Thử trên dev server ngày 2026-12-05 bằng `curl` với cookie
đăng nhập của iago.

## Kết quả thử

| Thử                                                          | Kết quả                                                                                                |
| ------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------ |
| `GET /json/users/me` với cookie `sessionid`                  | 200, JSON có `user_id`, `role`, `is_active`. **Không có header nào chứa danh tính.**                   |
| Cookie của Zulip                                             | `sessionid`, `csrftoken` đều `HttpOnly`, path `/` (production: `__Host-sessionid`, `__Host-csrftoken`) |
| `POST /json/user_uploads` không có CSRF                      | 400 `CSRF_FAILED`                                                                                      |
| `POST /json/user_uploads` với `X-CSRFToken` = giá trị cookie | 200, trả `url`                                                                                         |
| Mở file vừa upload: người upload / chưa đăng nhập            | 200 / 302 về trang đăng nhập                                                                           |
| Đăng xuất rồi gọi lại `GET /json/users/me`                   | 401 ngay lần gọi kế tiếp                                                                               |

## Thiết kế đã chốt

**Định tuyến.** Ứng dụng Việc chạy ở `/viec/` cùng tên miền với Zulip, nên
trình duyệt gửi kèm cookie phiên của Zulip.

- Production: thêm file `/etc/nginx/zulip-include/app.d/nosa-viec.conf`
  (`location /viec/ { proxy_pass http://127.0.0.1:<NOSA_VIEC_PORT>;
proxy_set_header Host $host; }`). Nginx của Zulip đã `include` thư mục này,
  không sửa lõi. Phải giữ header `Host` vì `web_api` so `Origin` với nó.
- Dev: `./tools/run-dev` chuyển `/viec/` sang cổng 9999 (cổng gốc + 8), là
  giá trị mặc định của `NOSA_VIEC_PORT`.

**Xác thực (ADR-011).** `web_api` nhận cookie từ request, tự gọi
`GET /json/users/me` của Zulip với đúng cookie đó ở **mỗi** request API,
không cache. Lý do:

- `/json/users/me` chỉ trả danh tính trong body JSON, nên `auth_request` của
  nginx không chuyển được user cho `web_api`.
- Không cache thì đăng xuất, bị vô hiệu hóa, đổi vai trò có hiệu lực ngay
  (AT-E2-02). Chi phí: thêm một request nội bộ mỗi lần gọi API.
- `web_api` chỉ chuyển tiếp cookie phiên của Zulip, không lưu, không ghi log.
- Mỗi request API tính vào giới hạn tốc độ của người dùng trên Zulip (mặc định
  200 request/phút); giao diện cần gộp request, không gọi dồn dập.

**Chống CSRF.** API `/viec/api/` xác thực bằng cookie nên phải chống CSRF cho
mọi method thay đổi dữ liệu:

- `GET /viec/api/me` trả giá trị cookie CSRF của Zulip trong trường
  `csrf_token`, vì JavaScript không đọc được cookie `HttpOnly`. Trang khác tên
  miền không đọc được phản hồi này (không bật CORS).
- Request `POST`/`PATCH`/`PUT`/`DELETE` tới `/viec/api/` phải có header
  `X-CSRFToken` khớp cookie CSRF (so sánh hằng thời gian) **và** header
  `Origin` (nếu có) khớp tên miền. Sai → 403.
- Cùng token này dùng cho `POST /json/user_uploads` gọi thẳng từ trình duyệt.
- Trang `/viec/` gửi `X-Frame-Options: DENY` và
  `Content-Security-Policy: frame-ancestors 'none'`.

**Đăng xuất.** Ứng dụng Việc không có phiên riêng, nên đăng xuất Zulip là đăng
xuất ứng dụng Việc. Khi API trả 401, trang chuyển về trang đăng nhập của Zulip
với `next=/viec/`.

**Upload.** Trình duyệt gọi thẳng `POST /json/user_uploads` của Zulip.
**Lưu ý cho E2-T15:** Zulip chỉ cho người khác mở file khi file được nhắc tới
trong một tin nhắn họ xem được. Vì vậy file đính kèm task phải được gửi thành
tin nhắn trong topic của task ở channel nhà; khi đó quyền xem file trùng với
quyền xem task (G8, AT-E2-29).

## Framework giao diện (ADR-010)

React + Vite + TypeScript. Kéo thả dùng `@dnd-kit` (có sẵn kéo thả bằng bàn
phím và thông báo cho trình đọc màn hình, cần cho AT-E2-13); nhiều lựa chọn thư
viện lịch và Gantt cho E2-T09. Mã nguồn ở `nosa_agent/web_ui/`, build ra file
tĩnh do `web_api` phục vụ.

## App di động (ADR-014)

Founder chọn làm bản web trước (2026-12-05). App di động đăng nhập bằng API
key và mở link bằng trình duyệt trong app, nên nhiều khả năng không có cookie
phiên Zulip. Phương án dự phòng (chưa làm): lệnh bot cấp link đăng nhập một lần
(hết hạn ≤ 60 giây, dùng một lần, gắn với người gửi), sau đó `/viec/` cấp phiên
riêng có path `/viec/`. AT-E2-02b chờ thử trên iOS và Android.
