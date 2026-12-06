# Cài đặt tổ chức khi triển khai cho khách

Các cài đặt dưới đây là cấu hình của tổ chức, không phải code. Áp một lần sau
khi tạo tổ chức cho khách. Bộ cài E8-T01 sẽ tự động hóa các bước này.

Chạy trong thư mục cài đặt Zulip (`/home/zulip/deployments/current` trên
production, `~/zulip` trong môi trường dev). Thay `<subdomain>` bằng subdomain
của tổ chức (để trống `""` nếu tổ chức dùng tên miền gốc).

```bash
./manage.py shell -c '
from zerver.actions.realm_settings import (
    do_set_realm_property,
    do_set_realm_user_default_setting,
)
from zerver.models import RealmUserDefault
from zerver.models.realms import RealmTopicsPolicyEnum, get_realm

realm = get_realm("<subdomain>")

# E0-T08: tiếng Việt cho người dùng mới và trang đăng nhập.
do_set_realm_property(realm, "default_language", "vi", acting_user=None)

# E0-T04: tổ chức cho phép "trò chuyện chung"; channel mới mặc định
# chỉ trò chuyện chung (đặt trong form tạo channel).
do_set_realm_property(
    realm, "topics_policy", RealmTopicsPolicyEnum.allow_empty_topic, acting_user=None
)

# E0-T09: giờ 24h cho người dùng mới.
defaults = RealmUserDefault.objects.get(realm=realm)
do_set_realm_user_default_setting(defaults, "twenty_four_hour_time", True, acting_user=None)
'
```

## Tên bot hệ thống

Bot hệ thống dùng chung cho mọi tổ chức trên một máy chủ, nên chỉ cần chạy một
lần cho mỗi máy chủ (chạy lại không sao):

```bash
./manage.py nosa_rename_system_bots
```

Đổi Notification Bot → "Thông báo", Welcome Bot → "Chào mừng", Email Gateway →
"Cổng email". Tên không đổi theo ngôn ngữ của người dùng. Người dùng đang mở
Uway Chat thấy tên mới sau khi tải lại trang.

## Ghi chú

- **Người dùng đã có** giữ cài đặt cũ; các giá trị trên áp cho người dùng tạo
  sau đó. Người dùng vẫn đổi được ngôn ngữ và kiểu giờ trong Cài đặt cá nhân.
- **Múi giờ** của người dùng lấy từ trình duyệt khi đăng ký (máy ở Việt Nam →
  `Asia/Ho_Chi_Minh`). Người dùng tạo qua API hoặc LDAP chưa có múi giờ; đặt
  trong Cài đặt cá nhân hoặc qua API `PATCH /api/v1/settings`.
- **Ngày tháng** hiển thị theo ngôn ngữ của người dùng; với tiếng Việt là ngày
  trước tháng (ví dụ "5 thg 12, 2026", "Thứ Bảy, 5 tháng 12, 2026").
- **Quyền chọn "chỉ trò chuyện chung"** khi tạo channel: chỉ người thuộc nhóm
  `can_set_topics_policy_group` của tổ chức (mặc định: quản trị viên). Muốn mọi
  thành viên tạo channel kiểu Zalo thì đổi nhóm này trong Cài đặt tổ chức →
  Quyền.
- **Quyền cho bot Trợ lý bật chủ đề** (ADR-013): khi giao việc đầu tiên trong
  một kênh "chỉ trò chuyện chung", bot đổi kênh sang cho phép chủ đề để mỗi
  việc có chủ đề riêng `#<mã> <tiêu đề>`. Bot cần nằm trong nhóm
  `can_set_topics_policy_group`: tạo nhóm người dùng (ví dụ "Trợ lý") chứa bot,
  rồi ở Cài đặt tổ chức → Quyền, cho "quản trị viên" và nhóm đó quyền cấu hình
  chủ đề của kênh. Nếu thiếu quyền, bot vẫn tạo việc và báo quản trị viên.
- **DB của Agent:** chạy `nosa_agent/scripts/create_db.sh` (E0-T05).
