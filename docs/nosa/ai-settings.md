# Cài đặt AI

Uway Chat có một cấu hình AI chung cho cả tổ chức (ADR-016). AI chỉ bổ
sung cho các tính năng sẵn có: khi AI tắt, chưa cấu hình, hoặc nhà cung
cấp lỗi, Trợ lý và ứng dụng Việc vẫn chạy bình thường.

## Ai cấu hình

Chủ sở hữu (Owner) và quản trị viên (Administrator) của tổ chức. Mở
**Cài đặt tổ chức → Cài đặt AI** trong chat, hoặc mục **Tổ chức → Cài
đặt AI** trong ứng dụng Việc. Thành viên khác chỉ thấy AI đang bật hay
tắt và model đang dùng.

## Các ô cần điền

| Ô           | Ý nghĩa                                                                                                                      |
| ----------- | ---------------------------------------------------------------------------------------------------------------------------- |
| Chế độ      | **Tắt**; **Nội bộ**: model chạy trên máy chủ của doanh nghiệp; **Cloud**: gửi nội dung ra nhà cung cấp bên ngoài              |
| Kiểu API    | **Tương thích OpenAI** cho OpenAI, Gemini, DeepSeek, Ollama, vLLM…; **Anthropic** cho Claude                                  |
| Base URL    | Địa chỉ API, ví dụ bên dưới                                                                                                   |
| Model       | Tên model theo nhà cung cấp                                                                                                   |
| API key     | Bắt buộc với Cloud, không bắt buộc với Nội bộ. Sau khi lưu chỉ hiện 4 ký tự cuối; để trống khi sửa để giữ key cũ              |
| Xác nhận    | Chế độ Cloud cần tick "khách hàng đã đồng ý bằng văn bản" (G4)                                                                 |

Ví dụ Base URL:

| Nhà cung cấp     | Kiểu API           | Base URL                                                   |
| ---------------- | ------------------ | ---------------------------------------------------------- |
| OpenAI           | Tương thích OpenAI | `https://api.openai.com/v1`                                |
| Google Gemini    | Tương thích OpenAI | `https://generativelanguage.googleapis.com/v1beta/openai`  |
| DeepSeek         | Tương thích OpenAI | `https://api.deepseek.com/v1`                              |
| Ollama nội bộ    | Tương thích OpenAI | `http://<máy chủ>:11434/v1`                                |
| Anthropic Claude | Anthropic          | `https://api.anthropic.com`                                |

Bấm **Kiểm tra kết nối** để thử trước khi lưu; lỗi của nhà cung cấp (sai
key, sai model…) hiện ngay dưới nút.

## Máy chủ

API key được mã hóa trong database bằng biến môi trường
`NOSA_SECRET_KEY` (xem `nosa_agent/.env.example`).
`tools/nosa/setup-viec.sh` tự tạo biến này. Nếu biến bị đổi, key đã lưu
không đọc được nữa: trang Cài đặt AI báo lỗi và cần nhập lại key.

Mỗi lần gọi AI được ghi vào bảng `ai_usage` (tính năng, model, số token,
thành công hay lỗi), không lưu nội dung câu hỏi và trả lời.
