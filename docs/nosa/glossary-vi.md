# Bảng thuật ngữ tiếng Việt cho Nosa Chat

Dùng cho mọi bản dịch giao diện (`locale/vi/`), tài liệu hướng dẫn và câu trả
lời của bot. Thuật ngữ riêng của Nosa ở mục cuối áp dụng từ E4 (lớp ghi đè), còn bản
dịch chung dùng cột "Dịch".

Quy tắc chung:

- Giọng văn: trung tính, lịch sự, ngắn gọn; xưng "bạn" với người dùng.
- Nút và menu: động từ đứng đầu, viết hoa chữ cái đầu ("Lưu thay đổi", "Gửi").
- Giữ nguyên: tên riêng (Zulip, GitHub, Markdown, API, URL, Bot, Emoji, GIF,
  Jitsi, Zoom), phím tắt, biến (`{name}`, `%(count)s`), thẻ HTML/z-tag.
- Không dùng: "stream", "luồng", "tin nhắn trực tiếp" (dùng "tin nhắn riêng").

| Tiếng Anh                          | Dịch                                               | Ghi chú                         |
| ---------------------------------- | -------------------------------------------------- | ------------------------------- |
| channel                            | kênh                                               | Không dùng "stream", "luồng"    |
| public / private channel           | kênh công khai / kênh riêng tư                     |                                 |
| web-public channel                 | kênh công khai trên web                            |                                 |
| topic                              | chủ đề                                             |                                 |
| general chat                       | trò chuyện chung                                   | Chủ đề trống                    |
| direct message (DM)                | tin nhắn riêng                                     |                                 |
| group direct message               | tin nhắn nhóm riêng                                |                                 |
| conversation                       | cuộc trò chuyện                                    |                                 |
| message                            | tin nhắn                                           |                                 |
| compose / compose box              | soạn tin / khung soạn tin                          |                                 |
| draft                              | bản nháp                                           |                                 |
| scheduled message                  | tin nhắn hẹn giờ                                   |                                 |
| reminder                           | lời nhắc                                           |                                 |
| inbox                              | Hộp thư                                            | Tên view                        |
| recent conversations               | Cuộc trò chuyện gần đây                            | Tên view                        |
| combined feed                      | Bảng tin tổng hợp                                  | Tên view                        |
| mentions                           | Lượt nhắc đến                                      | Tên view                        |
| starred messages                   | Tin nhắn gắn sao                                   |                                 |
| reactions                          | Cảm xúc                                            | Tên view; "reaction" = biểu cảm |
| mention / @-mention                | nhắc đến / @nhắc                                   |                                 |
| subscribe / unsubscribe (channel)  | tham gia / rời kênh                                | Tránh trùng với "follow"        |
| subscriber                         | thành viên kênh                                    |                                 |
| follow / unfollow (topic)          | theo dõi / bỏ theo dõi                             |                                 |
| mute / unmute                      | tắt tiếng / bật tiếng                              |                                 |
| resolve / unresolve topic          | đánh dấu đã giải quyết / bỏ đánh dấu đã giải quyết |                                 |
| unread                             | chưa đọc                                           |                                 |
| mark as read / unread              | đánh dấu đã đọc / chưa đọc                         |                                 |
| narrow / view                      | xem / chế độ xem                                   |                                 |
| filter                             | bộ lọc / lọc                                       |                                 |
| pin / unpin                        | ghim / bỏ ghim                                     |                                 |
| archive / unarchive                | lưu trữ / khôi phục                                |                                 |
| folder                             | thư mục                                            |                                 |
| organization (realm)               | tổ chức                                            |                                 |
| organization owner                 | chủ sở hữu tổ chức                                 |                                 |
| administrator                      | quản trị viên                                      |                                 |
| moderator                          | điều hành viên                                     |                                 |
| member                             | thành viên                                         |                                 |
| guest                              | khách                                              |                                 |
| user                               | người dùng                                         |                                 |
| user group                         | nhóm người dùng                                    |                                 |
| role                               | vai trò                                            |                                 |
| permission                         | quyền                                              |                                 |
| bot                                | bot                                                |                                 |
| integration                        | tích hợp                                           |                                 |
| webhook (incoming / outgoing)      | webhook (đến / đi)                                 |                                 |
| API key                            | khóa API                                           |                                 |
| settings                           | Cài đặt                                            |                                 |
| personal settings                  | Cài đặt cá nhân                                    |                                 |
| organization settings              | Cài đặt tổ chức                                    |                                 |
| preferences                        | Tùy chọn                                           |                                 |
| notifications                      | thông báo                                          |                                 |
| push notification                  | thông báo đẩy                                      |                                 |
| email notification                 | thông báo qua email                                |                                 |
| desktop notification               | thông báo trên máy tính                            |                                 |
| profile                            | hồ sơ                                              |                                 |
| custom profile field               | trường hồ sơ tùy chỉnh                             |                                 |
| avatar                             | ảnh đại diện                                       |                                 |
| status                             | trạng thái                                         |                                 |
| presence (active / idle / offline) | hoạt động / tạm vắng / ngoại tuyến                 |                                 |
| invite / invitation                | mời / lời mời                                      |                                 |
| sign up / log in / log out         | đăng ký / đăng nhập / đăng xuất                    |                                 |
| password                           | mật khẩu                                           |                                 |
| deactivate / reactivate            | vô hiệu hóa / kích hoạt lại                        |                                 |
| upload / attachment                | tải lên / tệp đính kèm                             |                                 |
| file                               | tệp                                                |                                 |
| link                               | liên kết                                           |                                 |
| linkifier                          | bộ tạo liên kết                                    |                                 |
| code playground                    | sân chơi mã                                        |                                 |
| emoji / custom emoji               | emoji / emoji tùy chỉnh                            |                                 |
| poll / to-do list                  | bình chọn / danh sách việc cần làm                 |                                 |
| keyboard shortcut                  | phím tắt                                           |                                 |
| search                             | tìm kiếm                                           |                                 |
| edit / delete / move               | chỉnh sửa / xóa / di chuyển                        |                                 |
| save / cancel / confirm            | lưu / hủy / xác nhận                               |                                 |
| default                            | mặc định                                           |                                 |
| export / import                    | xuất / nhập                                        |                                 |
| plan / billing                     | gói / thanh toán                                   |                                 |

## Thuật ngữ riêng của Nosa (đang áp dụng từ E4)

Cột "Dịch" ở trên là bản dịch chung (đóng góp ngược lên Zulip, ADR-015).
Bản của Uway Chat thay thêm các từ dưới đây bằng script
`tools/nosa/apply-vi-terms`; chạy lại script sau mỗi lần đồng bộ bản dịch từ
upstream.

| Tiếng Anh                | Nosa                  | Ghi chú                                   |
| ------------------------ | --------------------- | ----------------------------------------- |
| channel                  | nhóm                  | Quen thuộc với người dùng Zalo            |
| user group               | tổ                    | Tránh trùng với "nhóm"; subgroup → tổ con |
| default channel group    | bộ nhóm mặc định      |                                           |
| group channels by folder | xếp nhóm theo thư mục | "nhóm" là động từ trong bản dịch chung    |
| group direct message     | tin nhắn nhóm riêng   | Giữ như bản dịch chung                    |
| topic                    | chủ đề                |                                           |
| task app                 | Việc                  |                                           |
| assistant bot            | Trợ lý                |                                           |
