# Danh sách điểm thương hiệu Zulip (E0-T02)

Kết quả rà `git grep -i zulip` ngày 2026-12-04 trên nhánh
`security-dependency-bumps`. Dùng làm đầu vào cho E0-T03.

Phân loại:

- **Đổi**: người dùng Nosa Chat nhìn thấy, phải thay bằng thương hiệu Nosa.
- **Giữ**: không đổi, có lý do ghi kèm.
- **Để sau**: chỉ xuất hiện ở tính năng ta chưa bật hoặc chưa dùng; đổi khi
  bật tính năng đó.

## Quy mô

| Vùng | Số file | Số dòng có "zulip" |
|---|---|---|
| `templates/` | 282 | 2.617 |
| `web/templates/` | 194 | 715 |
| `web/src/` | 131 | 516 |
| `web/styles/` | 33 | 319 |
| `web/html/` | 2 | 10 |
| `static/` (không tính ảnh) | 6 | 8 |
| Chuỗi dịch phía web chứa "Zulip" | — | 60 / 2.335 |
| Chuỗi dịch phía server chứa "Zulip" | — | 99 / 1.498 |

Phần lớn số dòng là định danh code (class CSS `zulip-icon-*`, tên module, tên
DB), không hiển thị cho người dùng.

## 1. Đổi

| # | Điểm | Vị trí | Ghi chú |
|---|---|---|---|
| D1 | Favicon | `static/images/favicon.svg`, `static/images/favicon.png`; được nạp ở `templates/zerver/base.html` và vẽ lại số chưa đọc ở `web/src/favicon.ts` + `web/templates/favicon.svg.hbs` | Template favicon có vẽ logo, cần thay cả hình trong `.hbs` |
| D2 | Logo, icon ứng dụng | `static/images/logo/zulip-icon-*.{svg,png}`, `zulip-org-logo.svg`, `apple-touch-icon-precomposed.png` | Logo mặc định khi tổ chức chưa upload logo riêng |
| D3 | Logo email | `static/images/emails/email_logo.png`, `web/images/emails/logo.svg` | |
| D4 | Ảnh minh họa trong email | `static/images/emails/*.png` (`day2_*`, `digest`, `channels-and-topics`…) | Có ảnh chụp giao diện Zulip; cần chụp lại sau E0-T03/E4 |
| D5 | Tiêu đề tab trình duyệt | `web/src/narrow_title.ts` (giá trị dự phòng `"Zulip"`) | |
| D6 | Menu bánh răng | `web/src/gear_menu.ts`, `web/templates/popovers/navbar/navbar_gear_menu_popover.hbs`: "About Zulip", liên kết nâng cấp tới `zulip.readthedocs.io` | Mục "Zulip Cloud …" xem mục Để sau |
| D7 | Thông báo trên thanh trên | `web/src/navbar_alerts.ts`: "Zulip needs your permission…", "This Zulip server is running an old version…" | Chuỗi dịch, xem mục "Cách đổi" |
| D8 | Cửa sổ trợ giúp | `web/src/info_overlay.ts`: liên kết "Zulip website" | |
| D9 | Trang đăng nhập, đăng ký, lỗi | `templates/zerver/*.html`, `templates/zerver/portico_error_pages/`, `templates/zerver/config_error/`, `templates/zerver/create_user/`, `templates/zerver/create_realm/`, `templates/confirmation/` | |
| D10 | Email | `templates/zerver/emails/` (65 file; 53 file `.html`/`.source.html`) | Tiêu đề, chân email, nội dung chào mừng |
| D11 | 60 chuỗi dịch web, 99 chuỗi dịch server có chữ "Zulip" | `locale/vi/translations.json`, `locale/vi/LC_MESSAGES/django.po` | Xem mục "Cách đổi" |
| D13 | Logo xoay khi tải app | `templates/zerver/app/index.html` (SVG nhúng `.app-loading-logo`) | Bị sót ở lượt rà đầu, phát hiện khi chụp ảnh |
| D12 | Trang lỗi tĩnh | `web/html/5xx-cloud.html` | Chỉ dùng cho Zulip Cloud; nếu bộ cài E8 dùng trang 5xx khác thì chuyển sang Giữ |

## 2. Giữ

| # | Điểm | Lý do |
|---|---|---|
| G1 | `LICENSE`, `NOTICE`, ghi công tác giả | Bắt buộc theo Apache 2.0 |
| G2 | Class CSS và icon font `zulip-icon-*`, `tippy-zulip-*` | Định danh code, người dùng không thấy; đổi tên gây conflict lớn khi rebase (G6) |
| G3 | Tên package, module, DB, user hệ thống (`zulip` trong `zproject/`, `puppet/`, `SYSTEM_ONLY_REALMS`, `RABBITMQ_USERNAME`) | Nội bộ hạ tầng; đổi vi phạm G1 và G6 |
| G4 | Tên các bot hệ thống trong code (`notification-bot`, `welcome-bot`) | Tên hiển thị đổi được bằng cài đặt, không cần sửa code |
| G5 | Tài liệu dev `docs/`, `api_docs/`, `zerver/openapi/` | Dành cho lập trình viên; đổi gây conflict liên tục với upstream |
| G6 | Tên tích hợp và URL API của bên thứ ba (`templates/zerver/integrations/`) | Hướng dẫn kỹ thuật cho tích hợp; người cấu hình cần đúng tên upstream |
| G7 | `static/images/logo/README.md` | Tài liệu nội bộ về tài sản logo |
| G8 | Comment trong code (ví dụ `message_notifications.ts`: "Zulip is currently in focus") | Không hiển thị |

## 3. Để sau

| # | Điểm | Vị trí | Khi nào |
|---|---|---|---|
| S1 | Trang marketing, bảng giá, case study, chính sách | `templates/corporate/` (~140 file) | Chỉ chạy khi `CORPORATE_ENABLED`; Nosa không dùng. Không đổi |
| S2 | Mục "Zulip Cloud Free/Standard/Plus", "Sponsor Zulip" trong menu bánh răng | `navbar_gear_menu_popover.hbs`, `gear_menu.ts` | Chỉ hiện trên Zulip Cloud; kiểm tra lại ở E0-T03 rằng không hiện trên bản tự cài |
| S3 | Trang thanh toán | `templates/corporate/billing/`, `web/src/billing/` | Như S1 |
| S4 | Trang tích hợp cho người dùng (`/integrations/`) | `templates/zerver/integrations/` | Khi quyết định có công bố trang tích hợp cho khách |
| S5 | Help center | `starlight_help/` | E2-T22 viết tài liệu tiếng Việt riêng; trỏ liên kết trợ giúp sang đó |
| S6 | App di động, app desktop | Repo khác | E8-T03 |
| S7 | Biến thể logo BIMI cho email (`zulip-icon-bimi.svg`) | `static/images/logo/` | E8 khi cấu hình tên miền email production |

## Cách đổi đề xuất cho E0-T03

1. **Ảnh (D1–D4):** thay file ảnh, giữ nguyên tên file và đường dẫn. Diff nhỏ,
   ít conflict khi rebase.
2. **Chuỗi có thể dịch (D7, D11, phần lớn D9–D10):** thay "Zulip" → tên thương
   hiệu trong **lớp ghi đè bản dịch** của fork (ADR-015), không sửa chuỗi gốc
   tiếng Anh trong code. Người dùng chọn English vẫn thấy "Zulip" ở các chuỗi
   này; nếu cần đổi cả tiếng Anh thì phải thêm một locale ghi đè `en`, cần
   quyết định khi chốt ADR-015.
3. **Chuỗi cứng không dịch (D5, D6, D8, một phần D9–D10):** sửa trực tiếp, gom
   vào một hằng số/biến template duy nhất để mỗi lần rebase chỉ có ít điểm
   conflict.

Phụ thuộc: cần E0-T01 (tên hiển thị, logo, màu) trước khi làm E0-T03.
