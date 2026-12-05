# Đăng ký Zalo OA và Meta (E0-T06)

Cấu hình đã có sẵn trong `nosa_agent/.env.example`. Khi có tài khoản, chép
thành `nosa_agent/.env` và điền giá trị; không cần sửa code. Để trống thì cầu
nối tương ứng tắt.

**Hạn chót:** trước E6-T03 (tuần 17). Duyệt hồ sơ của Zalo và Meta có thể mất
vài tuần, nên nộp sớm.

**Không bao giờ** commit file `.env`, chụp màn hình có secret, hoặc dán secret
vào chat/issue (AT-E0-10, AT-E6-10).

## Zalo Official Account

1. Tạo Zalo OA tại https://oa.zalo.me (cần giấy phép kinh doanh để xác thực
   OA doanh nghiệp).
2. Tạo ứng dụng tại https://developers.zalo.me, liên kết với OA.
3. Trong ứng dụng: bật Webhook, đặt URL webhook là
   `https://<tên miền>/agent/webhooks/zalo` (chốt khi có tên miền), chọn sự kiện
   nhận tin nhắn của người dùng.
4. Điền vào `.env`:

| Biến | Lấy ở đâu |
|---|---|
| `ZALO_APP_ID` | Trang ứng dụng → App ID |
| `ZALO_APP_SECRET` | Trang ứng dụng → Secret key |
| `ZALO_OA_ID` | Trang quản lý OA → OA ID |
| `ZALO_OA_SECRET_KEY` | Ứng dụng → Webhook → OA Secret Key |
| `ZALO_OA_REFRESH_TOKEN` | Cấp quyền OA cho ứng dụng qua OAuth (công cụ API Explorer) |

## Facebook Page và Messenger

1. Tạo Facebook Page của doanh nghiệp.
2. Tạo app loại Business tại https://developers.facebook.com, thêm sản phẩm
   Messenger, liên kết Page.
3. Xác minh doanh nghiệp (Business Verification) và gửi App Review cho quyền
   `pages_messaging` — bắt buộc để nhắn tin với người ngoài danh sách tester.
4. Cấu hình webhook: URL `https://<tên miền>/agent/webhooks/meta`, Verify token
   = giá trị `META_WEBHOOK_VERIFY_TOKEN`, đăng ký sự kiện `messages`.
5. Điền vào `.env`:

| Biến | Lấy ở đâu |
|---|---|
| `META_APP_ID` | App Dashboard → App settings → Basic → App ID |
| `META_APP_SECRET` | App settings → Basic → App secret |
| `META_PAGE_ID` | Page → Giới thiệu → Page ID |
| `META_PAGE_ACCESS_TOKEN` | Messenger → Settings → tạo token cho Page |
| `META_WEBHOOK_VERIFY_TOKEN` | Tự đặt một chuỗi ngẫu nhiên |

Lưu ý: Messenger chỉ cho trả lời trong 24 giờ kể từ tin cuối của khách
(AT-E6-07).

## Ghi lại khi nộp

Ghi vào mục 9 của `NOSA_PLAN.md`: ngày nộp, người phụ trách, trạng thái duyệt
(không ghi secret).
