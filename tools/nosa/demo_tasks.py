# Seed Việc demo tasks for the people and channels of demo_data.py, by
# sending "@Trợ lý giao ..." messages as those people, so the agent
# creates the tasks, boards and topic cards exactly as in real use.
# Run demo_data.py first, with the agent running.
#
# Usage, inside the Zulip server:
#   ./manage.py shell -c "exec(open('tools/nosa/demo_tasks.py').read())"
#
# Optional environment variable: DEMO_REALM (realm string_id, default
# the root realm "").  Refuses to run twice.
import os
import time

from zerver.actions.message_send import check_send_stream_message
from zerver.actions.streams import bulk_add_subscriptions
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


def task_topics() -> list[tuple[Stream, str]]:
    rows = (
        Message.objects.filter(
            realm=realm,
            sender=bot,
            recipient_id__in=[KD.recipient_id, DA.recipient_id],
            subject__startswith="#",
        )
        .values_list("recipient_id", "subject")
        .distinct()
    )
    stream_by_recipient = {KD.recipient_id: KD, DA.recipient_id: DA}
    return [(stream_by_recipient[recipient_id], topic) for recipient_id, topic in rows]


if any("báo giá chính thức" in topic for _, topic in task_topics()):
    raise SystemExit("Demo tasks already exist in this realm.")

# The bot reads only channels it is subscribed to.
bulk_add_subscriptions(realm, [KD, DA], [bot], acting_user=u["nhat"])


def send(who: str, stream: Stream, topic: str, text: str) -> None:
    check_send_stream_message(u[who], client, stream.name, topic, text)


def assign(who: str, stream: Stream, assignee: str, rest: str) -> None:
    bot_mention = f"@**{bot.full_name}|{bot.id}**"
    person = f"@**{u[assignee].full_name}|{u[assignee].id}**"
    send(who, stream, "giao việc", f"{bot_mention} giao {person} {rest}")


before = len(task_topics())
TASKS = [
    ("anh", KD, "bao", "gửi báo giá chính thức cho Phúc An hạn mai 17h !cao"),
    ("ha", KD, "anh", "soạn hợp đồng cho Phúc An hạn thứ 6"),
    ("anh", KD, "nhat", "duyệt chiết khấu 10% cho Phúc An hạn hôm nay 17h !khẩn"),
    ("bao", KD, "tam", "tổng hợp doanh số tháng 11 hạn thứ 2"),
    ("quan", DA, "linh", "thiết kế mockup trang thanh toán hạn thứ 4 !cao"),
    ("quan", DA, "thang", "tích hợp API thanh toán VNPay từ mai hạn thứ 6"),
    ("quan", DA, "thang", "làm thông báo đẩy Android và iOS hạn thứ 7"),
    ("nhat", DA, "quan", "viết test tích hợp cho thanh toán hạn thứ 6"),
    ("quan", DA, "nhat", "duyệt giao diện thanh toán với khách hạn thứ 5"),
    ("thang", DA, "linh", "sửa lỗi đăng nhập trên Safari hạn hôm nay 17h !khẩn"),
]
for who, stream, assignee, rest in TASKS:
    assign(who, stream, assignee, rest)

print("Waiting for Trợ lý to create the tasks ...")
for _ in range(60):
    topics = task_topics()
    created = len(topics) - before
    print(f"  {created}/{len(TASKS)}")
    if created >= len(TASKS):
        break
    time.sleep(5)
print(f"Trợ lý created {created} of {len(TASKS)} tasks.")
if created < len(TASKS):
    raise SystemExit("Is the agent running? Check its log.")


def topic_of(words: str) -> tuple[Stream, str]:
    return next((stream, topic) for stream, topic in topics if words in topic)


stream, topic = topic_of("mockup trang thanh toán")
send("linh", stream, topic, "Em gửi bản nháp đầu tiên trên Figma rồi ạ, anh xem giúp em.")
send("quan", stream, topic, "Ổn rồi, thêm trạng thái lỗi khi thanh toán thất bại nhé.")
stream, topic = topic_of("báo giá chính thức")
send("bao", stream, topic, "Em đang chờ anh Nhật duyệt chiết khấu rồi gửi luôn ạ.")
stream, topic = topic_of("lỗi đăng nhập trên Safari")
send("linh", stream, topic, "xong")
stream, topic = topic_of("doanh số tháng 11")
send("tam", stream, topic, "xong")
print("Demo tasks created.")
