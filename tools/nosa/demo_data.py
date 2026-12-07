# Seed Vietnamese demo data (users of every role, channels, messages and
# the chat features around them) into the realm, for showing Uway Chat.
#
# Usage, inside the Zulip server:
#   ./manage.py shell -c "exec(open('tools/nosa/demo_data.py').read())"
#
# Optional environment variables: DEMO_REALM (realm string_id, default
# the root realm "") and DEMO_PASSWORD (password for new demo users).
# Refuses to run twice: it stops if the "Kinh doanh" channel exists.
import json
import os
from datetime import timedelta

from django.utils.timezone import now as timezone_now

from zerver.actions.create_user import do_create_user
from zerver.actions.message_edit import check_update_message
from zerver.actions.message_flags import do_update_message_flags
from zerver.actions.message_send import check_send_message
from zerver.actions.reactions import do_add_reaction
from zerver.actions.saved_snippets import do_create_saved_snippet
from zerver.actions.scheduled_messages import check_schedule_message
from zerver.actions.streams import bulk_add_subscriptions
from zerver.actions.submessage import do_add_submessage
from zerver.actions.user_groups import check_add_user_group
from zerver.actions.user_topics import do_set_user_topic_visibility_policy
from zerver.lib.emoji import get_emoji_data
from zerver.lib.markdown import render_message_markdown
from zerver.lib.streams import create_stream_if_needed
from zerver.models import Draft, Message, Realm, Stream, UserProfile, UserTopic
from zerver.models.clients import get_client
from zerver.models.users import get_user_by_delivery_email

realm = Realm.objects.get(string_id=os.environ.get("DEMO_REALM", ""))
password = os.environ.get("DEMO_PASSWORD", "UwayDemo@2026")
client = get_client("website")
if Stream.objects.filter(realm=realm, name="Kinh doanh").exists():
    raise SystemExit("Demo data already exists in this realm.")

R = UserProfile
PEOPLE = [
    # key, email, full name, role
    ("nhat", "nhatnguyen@uway.asia", "Nguyễn Nhật", R.ROLE_REALM_OWNER),
    ("ha", "le.thu.ha@uway.asia", "Lê Thu Hà", R.ROLE_REALM_OWNER),
    ("quan", "tran.minh.quan@uway.asia", "Trần Minh Quân", R.ROLE_REALM_ADMINISTRATOR),
    ("anh", "pham.ngoc.anh@uway.asia", "Phạm Ngọc Anh", R.ROLE_MODERATOR),
    ("thang", "vo.duc.thang@uway.asia", "Võ Đức Thắng", R.ROLE_MEMBER),
    ("linh", "dang.mai.linh@uway.asia", "Đặng Mai Linh", R.ROLE_MEMBER),
    ("bao", "hoang.gia.bao@uway.asia", "Hoàng Gia Bảo", R.ROLE_MEMBER),
    ("tam", "bui.thanh.tam@uway.asia", "Bùi Thanh Tâm", R.ROLE_MEMBER),
    ("huy", "ngo.quoc.huy@uway.asia", "Ngô Quốc Huy", R.ROLE_GUEST),
]
u: dict[str, UserProfile] = {}
for key, email, full_name, role in PEOPLE:
    try:
        u[key] = get_user_by_delivery_email(email, realm)
    except UserProfile.DoesNotExist:
        u[key] = do_create_user(
            email,
            password,
            realm,
            full_name,
            role=role,
            timezone="Asia/Ho_Chi_Minh",
            default_language="vi",
            acting_user=None,
        )
staff = [u[k] for k in ("nhat", "ha", "quan", "anh", "thang", "linh", "bao", "tam")]


def mention(key: str) -> str:
    return f"@**{u[key].full_name}**"


groups = {
    "ky-thuat": check_add_user_group(
        realm, "ky-thuat", [u["quan"], u["thang"], u["linh"]], "Đội kỹ thuật", acting_user=u["nhat"]
    ),
    "kinh-doanh": check_add_user_group(
        realm, "kinh-doanh", [u["anh"], u["bao"]], "Đội kinh doanh", acting_user=u["nhat"]
    ),
}

CHANNELS = [
    # name, description, private, members
    ("Kinh doanh", "Trao đổi khách hàng, báo giá và doanh số", False, staff + [u["huy"]]),
    ("Dự án Website Nosa", "Tiến độ dự án website và ứng dụng Nosa", False, staff),
    ("Kế toán - Hành chính", "Lương, thanh toán, nghỉ phép (kênh riêng)", True, staff),
]
channels = {}
for name, description, private, members in CHANNELS:
    stream, _ = create_stream_if_needed(
        realm, name, invite_only=private, stream_description=description, acting_user=u["nhat"]
    )
    bulk_add_subscriptions(realm, [stream], members, acting_user=u["nhat"])
    channels[name] = stream

start = timezone_now() - timedelta(days=3, hours=6)
clock = [start]


def send(
    sender: str, to: str | list[str], topic: str | None, content: str, gap: int = 4
) -> Message:
    clock[0] += timedelta(minutes=gap)
    if isinstance(to, str):
        result = check_send_message(
            u[sender],
            client,
            "stream",
            [channels[to].id],
            topic,
            content,
            forged=True,
            forged_timestamp=clock[0].timestamp(),
        )
    else:
        result = check_send_message(
            u[sender],
            client,
            "private",
            [u[k].id for k in to],
            None,
            content,
            forged=True,
            forged_timestamp=clock[0].timestamp(),
        )
    return Message.objects.get(id=result.message_id)


def react(message: Message, *pairs: tuple[str, str]) -> None:
    for key, emoji_name in pairs:
        emoji_data = get_emoji_data(realm.id, emoji_name)
        do_add_reaction(
            u[key], message, emoji_name, emoji_data.emoji_code, emoji_data.reaction_type
        )


def vote(message: Message, voter: str, option_index: int) -> None:
    do_add_submessage(
        realm,
        u[voter].id,
        message.id,
        "widget",
        json.dumps({"type": "vote", "key": f"canned,{option_index}", "vote": 1}),
    )


def strike(message: Message, user: str, task_index: int) -> None:
    do_add_submessage(
        realm,
        u[user].id,
        message.id,
        "widget",
        json.dumps({"type": "strike", "key": f"{task_index},canned"}),
    )


# --- Kinh doanh ---
KD = "Kinh doanh"
t = "Khách hàng Phúc An - báo giá"
m = send(
    "bao",
    KD,
    t,
    "Chào cả nhà, bên **Phúc An** vừa gọi lại hỏi báo giá gói chat nội bộ cho 120 nhân viên. Họ cần trước thứ Sáu ạ.",
)
send(
    "anh",
    KD,
    t,
    f"{mention('bao')} em gửi chị bảng nhu cầu chi tiết nhé. Họ có cần tích hợp Zalo OA không em?",
)
send(
    "bao", KD, t, "Dạ có chị, họ muốn khách nhắn Zalo thì nhân viên trả lời ngay trong chat nội bộ."
)
m_quote = send(
    "anh",
    KD,
    t,
    "Ok, chị lên báo giá theo mẫu cũ:\n\n| Hạng mục | Đơn giá | SL |\n|---|---|---|\n| Bản quyền / người dùng / tháng | 45.000đ | 120 |\n| Tích hợp Zalo OA | 8.000.000đ | 1 |\n| Đào tạo tại chỗ | 3.000.000đ | 1 |",
)
react(m_quote, ("bao", "+1"), ("ha", "+1"), ("nhat", "heart"))
send("ha", KD, t, f"Giá ổn. {mention('anh')} cho họ chiết khấu 10% nếu ký hợp đồng 12 tháng nhé.")
send(
    "huy",
    KD,
    t,
    "Chào anh chị, em là Huy bên Phúc An. Em đã nhận được báo giá, bên em sẽ phản hồi trong tuần này ạ :smile:",
    gap=90,
)
react(
    send("anh", KD, t, "Cảm ơn anh Huy, có gì anh cứ nhắn trực tiếp ở đây nhé!"),
    ("huy", "thumbs_up"),
)

t = "Doanh số tháng 11"
send(
    "anh",
    KD,
    t,
    "Tổng kết doanh số tháng 11:\n- Hợp đồng mới: **7**\n- Doanh thu: **412 triệu** (đạt 103% chỉ tiêu)\n- Gia hạn: 12/14 khách",
    gap=300,
)
react(
    send("ha", KD, t, "Tuyệt vời, cảm ơn @*kinh-doanh* :tada:"),
    ("anh", "heart"),
    ("bao", "heart"),
    ("nhat", "tada"),
)
poll = send(
    "anh",
    KD,
    t,
    "/poll Liên hoan mừng vượt chỉ tiêu ở đâu?\nLẩu nấm Ashima\nNướng Gogi\nHải sản Bé Mặn",
)
for voter, idx in (("bao", 2), ("ha", 0), ("nhat", 2), ("thang", 1), ("linh", 2), ("tam", 0)):
    vote(poll, voter, idx)

# --- Dự án Website Nosa ---
DA = "Dự án Website Nosa"
t = "Sprint 12 - kế hoạch"
send(
    "quan",
    DA,
    t,
    "Chào @*ky-thuat*, sprint 12 bắt đầu từ hôm nay đến hết thứ Sáu tuần sau. Mục tiêu chính: **trang thanh toán** và **thông báo đẩy**.",
    gap=60,
)
todo = send(
    "quan",
    DA,
    t,
    "/todo Việc cần làm sprint 12\nThiết kế trang thanh toán: Linh làm mockup trên Figma\nAPI thanh toán VNPay: Thắng\nThông báo đẩy Android/iOS: Thắng\nViết test tích hợp: Quân\nDuyệt giao diện với khách: Anh Nhật",
)
strike(todo, "linh", 0)
strike(todo, "thang", 1)
send(
    "linh",
    DA,
    t,
    "Em gửi mockup trang thanh toán ạ: https://www.figma.com/file/uway-nosa-checkout\nMọi người góp ý giúp em nhé.",
)
react(
    send(
        "nhat",
        DA,
        t,
        f"{mention('linh')} đẹp lắm em. Nút **Thanh toán** nên để cố định dưới màn hình trên điện thoại.",
    ),
    ("linh", "+1"),
)
edited = send("linh", DA, t, "Dạ em sửa luôn chiều nay ạ.")
# The edit time limit has passed for back-dated messages, so record the
# edit directly instead of going through check_update_message.
edited.edit_history = json.dumps(
    [
        {
            "user_id": u["linh"].id,
            "timestamp": int(edited.date_sent.timestamp()) + 600,
            "prev_content": edited.content,
        }
    ]
)
edited.content = "Dạ em sửa xong rồi ạ, link Figma ở trên đã cập nhật bản mới :check_mark:"
edited.rendered_content = render_message_markdown(edited, edited.content).rendered_content
edited.last_edit_time = edited.date_sent + timedelta(minutes=10)
edited.save(update_fields=["edit_history", "content", "rendered_content", "last_edit_time"])

t = "Lỗi đăng nhập trên Safari"
send(
    "thang",
    DA,
    t,
    "Có khách báo không đăng nhập được trên Safari iOS 17. Log server:\n```text\n[ERROR] CSRF verification failed: Referer checking failed - no Referer.\n```",
    gap=200,
)
send(
    "quan",
    DA,
    t,
    "Do Safari chặn cookie bên thứ ba. Em kiểm tra lại `SameSite` của cookie phiên nhé.",
)
send("thang", DA, t, "Đúng rồi anh, em đổi sang `SameSite=Lax` là đăng nhập được. Em tạo PR rồi ạ.")
fix = send("quan", DA, t, "Đã review và deploy lên staging. Mọi người thử lại giúp nhé.")
react(fix, ("nhat", "+1"), ("thang", "rocket"))
check_update_message(
    u["quan"],
    fix.id,
    topic_name="✔ Lỗi đăng nhập trên Safari",
    propagate_mode="change_all",
    send_notification_to_old_thread=False,
    send_notification_to_new_thread=False,
)

t = "Họp demo khách hàng"
send(
    "nhat",
    DA,
    t,
    "Thứ Năm 14h mình demo cho khách tại phòng họp tầng 3. ||Nhớ chuẩn bị dữ liệu mẫu tiếng Việt cho đẹp nhé.||",
    gap=120,
)
send(
    "anh",
    DA,
    t,
    "> Thứ Năm 14h mình demo cho khách\n\nEm sẽ mời thêm anh Huy bên Phúc An tham dự ạ.",
)

# --- Kế toán - Hành chính ---
KT = "Kế toán - Hành chính"
t = "Lương tháng 11"
send(
    "tam",
    KT,
    t,
    "Thông báo: lương tháng 11 sẽ được chuyển khoản vào **ngày 05/12**. Ai thay đổi số tài khoản vui lòng báo em trước ngày 03/12.",
    gap=60,
)
react(send("thang", KT, t, "Em cảm ơn chị Tâm ạ :pray:"), ("tam", "smile"))
t = "Nghỉ phép cuối năm"
send(
    "ha",
    KT,
    t,
    "Công ty nghỉ Tết Dương lịch từ **01/01 đến 02/01**. Mọi người đăng ký nghỉ phép thêm vào bảng dưới đây.",
    gap=30,
)
leave = send(
    "tam",
    KT,
    t,
    "/poll Anh chị dự kiến nghỉ thêm ngày nào?\nKhông nghỉ thêm\nNghỉ thêm 31/12\nNghỉ thêm 03/01",
)
for voter, idx in (("thang", 1), ("linh", 2), ("bao", 0), ("nhat", 0), ("quan", 1)):
    vote(leave, voter, idx)
t = "Thanh toán hóa đơn"
send(
    "tam",
    KT,
    t,
    f"{mention('nhat')} anh duyệt giúp em hóa đơn hosting tháng 12 (2.350.000đ) nhé.",
    gap=50,
)

# --- Nhắn riêng và nhóm ---
send(
    "ha",
    ["nhat"],
    None,
    "Nhật ơi, chiều nay em rảnh không? Chị muốn bàn về kế hoạch tuyển dụng quý 1.",
    gap=20,
)
send("nhat", ["ha"], None, "Dạ em rảnh sau 15h chị ạ.")
send("ha", ["nhat"], None, "Ok, 15h30 phòng họp nhỏ nhé :+1:")
send(
    "quan",
    ["nhat", "thang"],
    None,
    "Nhóm mình chốt lịch bảo trì server tối thứ Bảy nhé, từ 22h đến 23h.",
    gap=30,
)
send("thang", ["nhat", "quan"], None, "Em ok. Em sẽ sao lưu database trước 21h30.")
dm = send("nhat", ["quan", "thang"], None, "Duyệt. Nhớ thông báo trên kênh chung trước 1 ngày nhé.")
react(dm, ("quan", "+1"), ("thang", "+1"))
send(
    "tam",
    ["nhat"],
    None,
    "Anh Nhật ơi, em gửi anh bảng chi phí quý 4 trong kênh Kế toán rồi ạ.",
    gap=40,
)

# --- Tính năng cá nhân của Nhật ---
do_update_message_flags(u["nhat"], "add", "starred", [m_quote.id, todo.id, fix.id])
do_create_saved_snippet(
    "Chào khách hàng",
    "Chào anh/chị, cảm ơn anh/chị đã liên hệ Uway. Em có thể hỗ trợ gì ạ?",
    u["nhat"],
)
do_create_saved_snippet(
    "Xác nhận lịch họp", "Em xác nhận lịch họp lúc __ giờ, ngày __. Hẹn gặp anh/chị!", u["nhat"]
)
Draft.objects.create(
    user_profile=u["nhat"],
    recipient=channels[DA].recipient,
    topic="Họp demo khách hàng",
    content="Em đã chuẩn bị xong slide demo, gồm các phần: ",
    last_edit_time=timezone_now(),
)
check_schedule_message(
    u["nhat"],
    client,
    "stream",
    [channels[DA].id],
    "Họp demo khách hàng",
    "Nhắc mọi người: 14h hôm nay demo cho khách, có mặt trước 15 phút nhé!",
    timezone_now() + timedelta(days=1),
)
do_set_user_topic_visibility_policy(
    u["nhat"], channels[KT], "Lương tháng 11", visibility_policy=UserTopic.VisibilityPolicy.FOLLOWED
)
print("Demo data created. Password for new demo users:", password)
