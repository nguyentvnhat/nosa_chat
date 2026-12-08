# Seed demo data for E3 on top of demo_data.py and demo_tasks.py:
# recurring tasks, one of them completed so its next occurrence shows,
# and a conversation for the morning summary.  Like demo_tasks.py, it
# sends chat messages as the demo people, so the agent does the work.
# Run with the agent running.
#
# Usage, inside the Zulip server:
#   ./manage.py shell -c "exec(open('tools/nosa/demo_e3.py').read())"
# then, to post the summary of today's conversation without waiting
# for 8:00 tomorrow, in the agent:
#   python -m nosa_agent summarize --today
#
# Optional environment variable: DEMO_REALM (realm string_id, default
# the root realm "").  Refuses to run twice.
import os
import time

from zerver.actions.message_send import check_send_stream_message
from zerver.models import Message, Realm, Stream, UserProfile
from zerver.models.clients import get_client
from zerver.models.users import get_user_by_delivery_email

realm = Realm.objects.get(string_id=os.environ.get("DEMO_REALM", ""))
client = get_client("website")
bot = get_user_by_delivery_email(f"tro-ly-bot@{realm.get_bot_domain()}", realm)
KD = Stream.objects.get(realm=realm, name="Kinh doanh")
DA = Stream.objects.get(realm=realm, name="Dự án Website Nosa")

EMAILS = {
    "nhat": "nhatnguyen@uway.asia",
    "ha": "le.thu.ha@uway.asia",
    "quan": "tran.minh.quan@uway.asia",
    "anh": "pham.ngoc.anh@uway.asia",
    "thang": "vo.duc.thang@uway.asia",
    "linh": "dang.mai.linh@uway.asia",
    "bao": "hoang.gia.bao@uway.asia",
    "tam": "bui.thanh.tam@uway.asia",
}
u: dict[str, UserProfile] = {
    key: get_user_by_delivery_email(email, realm) for key, email in EMAILS.items()
}


def bot_topics(words: str) -> list[tuple[Stream, str]]:
    """Task topics the bot posted in, whose name contains `words`."""
    stream_by_recipient = {KD.recipient_id: KD, DA.recipient_id: DA}
    rows = (
        Message.objects.filter(
            realm=realm,
            sender=bot,
            recipient_id__in=list(stream_by_recipient),
            subject__startswith="#",
            subject__contains=words,
        )
        .values_list("recipient_id", "subject")
        .distinct()
    )
    return [(stream_by_recipient[recipient_id], topic) for recipient_id, topic in rows]


def wait_for_topics(words: str, count: int) -> list[tuple[Stream, str]]:
    for _ in range(60):
        topics = bot_topics(words)
        if len(topics) >= count:
            return topics
        time.sleep(2)
    raise SystemExit(f"Trợ lý did not post {count} task(s) about {words!r}; is the agent running?")


if bot_topics("báo cáo doanh số tuần"):
    raise SystemExit("E3 demo data already exists in this realm.")


def send(who: str, stream: Stream, topic: str, text: str) -> None:
    check_send_stream_message(u[who], client, stream.name, topic, text)
    # Keeps messages in order and the agent's replies between them.
    time.sleep(1)


def assign(who: str, stream: Stream, assignee: str, rest: str) -> None:
    bot_mention = f"@**{bot.full_name}|{bot.id}**"
    person = f"@**{u[assignee].full_name}|{u[assignee].id}**"
    send(who, stream, "giao việc", f"{bot_mention} giao {person} {rest}")


# --- Recurring tasks (E3-T05) ---
RECURRING = [
    ("ha", KD, "tam", "gửi báo cáo doanh số tuần hạn thứ 2 9h hằng tuần"),
    ("nhat", KD, "ha", "chốt công nợ khách hàng hạn thứ 6 hằng tháng !cao"),
    ("quan", DA, "thang", "cập nhật tiến độ sprint lên bảng việc hạn mai 17h hằng ngày"),
    ("quan", DA, "linh", "họp review thiết kế với team hạn thứ 4 10h hằng tuần"),
]
for who, stream, assignee, rest in RECURRING:
    assign(who, stream, assignee, rest)
for words in ("báo cáo doanh số tuần", "công nợ", "tiến độ sprint", "review thiết kế"):
    wait_for_topics(words, 1)
print(f"Trợ lý created {len(RECURRING)} recurring tasks.")

# Completing a recurring task makes Trợ lý create and post the next one.
[(stream, topic)] = bot_topics("tiến độ sprint")
send("thang", stream, topic, "Đã cập nhật xong tiến độ sprint hôm nay.")
send("thang", stream, topic, "xong")
wait_for_topics("tiến độ sprint", 2)
print("Completed one recurring task; Trợ lý posted the next occurrence.")

# --- Conversation for the morning summary (E3-T06) ---
CHAT = [
    ("anh", "Khách Phúc An vừa gọi, họ đồng ý chiết khấu 10% và muốn ký trước 20/12."),
    ("bao", "Em sẽ gửi báo giá chính thức kèm điều khoản bảo hành 12 tháng trong chiều nay."),
    ("ha", "Ok, nhớ ghi rõ lịch thanh toán 2 đợt: 50% khi ký, 50% khi nghiệm thu."),
    ("tam", "Doanh số tháng 11 tăng 18% so với tháng 10, chủ yếu từ khách cũ quay lại."),
    ("ha", "Tuần sau mình họp tổng kết quý, mọi người chuẩn bị số liệu theo khách hàng nhé."),
    ("anh", "Bên Đông Á hỏi gói dùng thử 30 ngày, em báo họ chờ chị Hà duyệt."),
]
for who, text in CHAT:
    send(who, KD, "", text)
print("Demo E3 data created.  Post today's summary with: python -m nosa_agent summarize --today")
