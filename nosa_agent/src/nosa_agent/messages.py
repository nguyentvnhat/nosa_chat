"""Texts the bot posts, in Vietnamese and English (AT-E0-18).

Zulip's API does not expose other users' language settings, so the
bot writes in the organization's default language.
"""

from datetime import datetime

from nosa_agent.commands import TIMEZONE
from nosa_agent.store.models import TaskPriority

TEXTS = {
    "vi": {
        "card": (
            "**{topic}**\n"
            "Người phụ trách: {assignee}\n"
            "Người giao: {creator}\n"
            "{dates}"
            "Ưu tiên: {priority}\n\n"
            "Thả :check: vào tin này hoặc gõ `xong` trong chủ đề khi hoàn thành."
        ),
        "unassigned": "Chưa giao",
        "start": "Bắt đầu: {value}\n",
        "due": "Hạn: {value}\n",
        "created": "Đã tạo việc {link} cho {assignee}.",
        "assigned_to_you": "{creator} giao cho bạn việc {link}.\n{dates}",
        "assign_in_channel": (
            "Hãy giao việc trong một nhóm có Trợ lý, để mọi người trong nhóm cùng theo dõi."
        ),
        "user_not_found": "Không tìm thấy người dùng `{name}`.",
        "user_ambiguous": (
            "Có nhiều người tên `{name}`. Hãy chọn đúng người trong gợi ý khi gõ `@`."
        ),
        "user_deactivated": "{name} đã bị vô hiệu hóa, không thể nhận việc.",
        "assignee_cannot_view": (
            "{name} không xem được nhóm này nên không thể nhận việc ở đây. "
            "Hãy thêm {name} vào nhóm trước."
        ),
        "topics_disabled": (
            "Đã tạo việc #{number}, nhưng nhóm này đang tắt chủ đề nên Trợ lý chưa đăng "
            "được thẻ việc. Quản trị viên hãy bật chủ đề cho nhóm, hoặc cho Trợ lý quyền "
            "đổi chế độ chủ đề (xem docs/nosa/org-setup.md)."
        ),
        "my_tasks_header": "**Việc của bạn** ({total} việc đang mở, trang {page}/{pages})",
        "my_tasks_empty": "Bạn không có việc nào đang mở.",
        "my_tasks_more": "Gõ `việc của tôi {next}` để xem trang sau.",
        "my_tasks_due": "hạn {value}",
        "my_tasks_overdue": "**quá hạn** {value}",
        "completed": ":check: {user} đã hoàn thành việc này.",
        "reopened": "↩️ {user} đã mở lại việc này.",
        "moved": "➡️ {user} đã chuyển việc này sang cột **{column}**.",
        "not_member": (
            "Lưu ý: {bot} chưa ở trong nhóm này nên chưa đọc được tin `xong` trong chủ đề "
            "việc. Hãy thêm {bot} vào nhóm (Cài đặt nhóm → Thành viên). Trong lúc chờ, "
            "bấm Hoàn thành trong [ứng dụng Việc](/viec/)."
        ),
        "read_only": "Nhóm này đã được lưu trữ nên việc #{number} chỉ xem được, không đổi được.",
        "digest_header": "**Cập nhật các việc của bạn**",
        "digest_assigned": "{actors} giao việc cho {user}",
        "digest_unassigned": "{actors} bỏ người phụ trách",
        "digest_moved": "{actors} chuyển sang cột **{column}**",
        "digest_completed": "{actors} đã hoàn thành",
        "digest_reopened": "{actors} đã mở lại, việc ở cột **{column}**",
        "digest_due": "{actors} đổi hạn: {old} → {new}",
        "digest_no_date": "không có hạn",
        "digest_comments": "{count} bình luận mới của {actors}",
        "digest_footer": ("Chọn mức nhận thông báo ở [ứng dụng Việc](/viec/) → **Thông báo**."),
        "urgent": "Khẩn",
        "high": "Cao",
        "medium": "Trung bình",
        "low": "Thấp",
    },
    "en": {
        "card": (
            "**{topic}**\n"
            "Assignee: {assignee}\n"
            "Assigned by: {creator}\n"
            "{dates}"
            "Priority: {priority}\n\n"
            "React with :check: to this message or type `xong` in this topic when done."
        ),
        "start": "Starts: {value}\n",
        "due": "Due: {value}\n",
        "created": "Created task {link} for {assignee}.",
        "unassigned": "Unassigned",
        "assigned_to_you": "{creator} assigned you {link}.\n{dates}",
        "assign_in_channel": (
            "Please assign tasks in a channel that Trợ lý is in, so everyone there can follow."
        ),
        "user_not_found": "I can't find a user called `{name}`.",
        "user_ambiguous": (
            "Several people are called `{name}`. Pick the right one from the `@` suggestions."
        ),
        "user_deactivated": "{name} is deactivated and can't receive tasks.",
        "assignee_cannot_view": (
            "{name} can't see this channel, so they can't get tasks here. "
            "Add {name} to the channel first."
        ),
        "topics_disabled": (
            "Created task #{number}, but this channel doesn't allow topics, so I couldn't "
            "post the task card. An administrator can enable topics for the channel or let "
            "Trợ lý change the topics setting (see docs/nosa/org-setup.md)."
        ),
        "my_tasks_header": "**Your tasks** ({total} open, page {page}/{pages})",
        "my_tasks_empty": "You have no open tasks.",
        "my_tasks_more": "Type `việc của tôi {next}` for the next page.",
        "my_tasks_due": "due {value}",
        "my_tasks_overdue": "**overdue** {value}",
        "completed": ":check: {user} completed this task.",
        "reopened": "↩️ {user} reopened this task.",
        "moved": "➡️ {user} moved this task to **{column}**.",
        "not_member": (
            "Note: {bot} isn't in this channel, so it can't read `xong` in task topics. "
            "Add {bot} to the channel (channel settings → Subscribers). Until then, click "
            "Hoàn thành in the [Việc app](/viec/)."
        ),
        "read_only": "This channel is archived, so task #{number} is read-only.",
        "digest_header": "**Updates to your tasks**",
        "digest_assigned": "{actors} assigned it to {user}",
        "digest_unassigned": "{actors} removed the assignee",
        "digest_moved": "{actors} moved it to **{column}**",
        "digest_completed": "{actors} completed it",
        "digest_reopened": "{actors} reopened it, in **{column}**",
        "digest_due": "{actors} changed the deadline: {old} → {new}",
        "digest_no_date": "none",
        "digest_comments": "{count} new comments from {actors}",
        "digest_footer": "Choose which updates you get in the [Việc app](/viec/) → **Thông báo**.",
        "urgent": "Urgent",
        "high": "High",
        "medium": "Medium",
        "low": "Low",
    },
}


def language_key(language: str) -> str:
    return "en" if language.startswith("en") else "vi"


def text(language: str, key: str, **params: object) -> str:
    return TEXTS[language_key(language)][key].format(**params)


def format_when(value: datetime) -> str:
    """Vietnamese date format, 24-hour clock (E0-T09)."""
    return value.astimezone(TIMEZONE).strftime("%d/%m/%Y %H:%M")


def format_dates(language: str, start_at: datetime | None, due_at: datetime | None) -> str:
    dates = ""
    if start_at is not None:
        dates += text(language, "start", value=format_when(start_at))
    if due_at is not None:
        dates += text(language, "due", value=format_when(due_at))
    return dates


def priority_label(language: str, priority: str) -> str:
    return text(language, TaskPriority(priority).value)
