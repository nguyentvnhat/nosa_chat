// The permissions page at /pq/, for the organization's administrators:
// what each permission allows, who has it by default and where to
// change it. The defaults are Zulip's, from zerver/models/realms.py,
// streams.py and groups.py, and nosa_agent's checks for tasks.
//
// Text may use **bold** and `keys`.

import type {Group} from "../huong_dan/content.ts";

const ORG_PERMISSIONS =
    "Vào **Cài đặt** (bánh răng trên thanh xanh) → **Cài đặt tổ chức** → mục **Quyền của tổ chức** (`/cai-dat/#organization/organization-permissions`).";

export const groups: Group[] = [
    {
        title: "Vai trò",
        topics: [
            {
                id: "vai-tro",
                title: "Năm vai trò",
                icon: "users",
                summary: "Chủ sở hữu, quản trị viên, điều hành viên, thành viên, khách.",
                blocks: [
                    {
                        type: "text",
                        text: "Mỗi người có đúng một vai trò. Vai trò cao hơn có mọi quyền của vai trò thấp hơn. Phần lớn các quyền bên dưới được cấp cho một vai trò (hay một tổ), nên đổi vai trò là cách nhanh nhất để đổi quyền của một người.",
                    },
                    {
                        type: "table",
                        head: ["Vai trò", "Mặc định được làm"],
                        rows: [
                            [
                                "**Chủ sở hữu**",
                                "Mọi thứ. Chỉ chủ sở hữu mới quản lý được mọi tổ, tạo nhóm công khai trên web, và cấp hay bỏ vai trò chủ sở hữu.",
                            ],
                            [
                                "**Quản trị viên**",
                                "Cài đặt tổ chức, quản lý người dùng, xóa mọi tin nhắn, xóa chủ đề, nhắc cả nhóm bằng @all, tạo link mời dùng lại, đổi **Cài đặt AI**.",
                            ],
                            [
                                "**Điều hành viên**",
                                "Di chuyển và đánh dấu xong chủ đề ở mọi nhóm, sửa **Trạng thái công việc**, hoàn thành hay mở lại bất kỳ việc nào.",
                            ],
                            [
                                "**Thành viên**",
                                "Tạo nhóm công khai và riêng tư, mời người mới, tạo tổ, thêm emoji, tạo bot, thêm người vào nhóm.",
                            ],
                            [
                                "**Khách**",
                                "Chỉ thấy các nhóm mình được thêm vào. Không thấy **Quản lý nhóm** và **Quản lý tổ** trong menu cài đặt.",
                            ],
                        ],
                    },
                ],
            },
            {
                id: "doi-vai-tro",
                title: "Đổi vai trò của một người",
                icon: "user-plus",
                summary: "Chỉ quản trị viên trở lên.",
                blocks: [
                    {
                        type: "steps",
                        items: [
                            "Bấm **Cài đặt** (bánh răng trên thanh xanh) → **Người dùng** (`/cai-dat/#organization/users`).",
                            "Tìm người cần đổi, bấm biểu tượng bút ở cuối dòng.",
                            "Chọn vai trò mới ở ô **Vai trò người dùng**, rồi bấm **Lưu thay đổi**.",
                        ],
                    },
                    {
                        type: "tip",
                        text: "Chỉ chủ sở hữu mới cấp hay bỏ được vai trò **Chủ sở hữu**. Tổ chức luôn phải còn ít nhất một chủ sở hữu.",
                    },
                ],
            },
        ],
    },
    {
        title: "Quyền của tổ chức",
        topics: [
            {
                id: "tao-nhom-moi-nguoi",
                title: "Tạo nhóm, mời người",
                icon: "hash",
                summary: "Ai được tạo nhóm, mời người mới và thêm người vào nhóm.",
                blocks: [
                    {type: "text", text: ORG_PERMISSIONS},
                    {
                        type: "table",
                        head: ["Quyền", "Mặc định"],
                        rows: [
                            ["Ai có thể tạo nhóm công khai", "Thành viên"],
                            ["Ai có thể tạo nhóm riêng tư", "Thành viên"],
                            ["Ai có thể tạo nhóm công khai trên web", "Chủ sở hữu"],
                            [
                                "Ai có thể gửi lời mời qua email đến người dùng mới",
                                "Thành viên",
                            ],
                            [
                                "Ai có thể tạo liên kết mời có thể dùng lại",
                                "Quản trị viên",
                            ],
                            ["Ai có thể thêm người khác vào nhóm", "Thành viên"],
                        ],
                    },
                    {
                        type: "tip",
                        text: "Muốn chỉ quản trị viên được lập nhóm mới thì đổi hai quyền tạo nhóm sang **Quản trị viên**.",
                    },
                ],
            },
            {
                id: "to-bot-emoji",
                title: "Tổ, bot và emoji",
                icon: "users",
                summary: "Ai được tạo tổ, quản lý tổ, tạo bot và thêm emoji.",
                blocks: [
                    {type: "text", text: ORG_PERMISSIONS},
                    {
                        type: "table",
                        head: ["Quyền", "Mặc định"],
                        rows: [
                            ["Ai có thể tạo tổ", "Thành viên"],
                            ["Ai có thể quản lý tất cả tổ", "Chủ sở hữu"],
                            [
                                "Ai có thể tạo bot gửi tin nhắn vào Uway Chat",
                                "Thành viên",
                            ],
                            ["Ai có thể thêm emoji tùy chỉnh", "Thành viên"],
                        ],
                    },
                ],
            },
            {
                id: "sua-xoa-tin",
                title: "Sửa và xóa tin nhắn",
                icon: "edit",
                summary: "Ai được xóa tin, và trong bao lâu sau khi gửi.",
                blocks: [
                    {type: "text", text: ORG_PERMISSIONS},
                    {
                        type: "table",
                        head: ["Quyền", "Mặc định"],
                        rows: [
                            ["Ai có thể xóa bất kỳ tin nhắn nào", "Quản trị viên"],
                            [
                                "Ai có thể xóa tin nhắn của chính họ ở mọi nơi",
                                "Mọi người",
                            ],
                            [
                                "Ai có thể cho phép người dùng xóa tin nhắn trong các nhóm họ quản lý",
                                "Điều hành viên",
                            ],
                            ["Giới hạn thời gian chỉnh sửa tin nhắn", "10 phút"],
                            ["Thời hạn xóa tin nhắn", "10 phút"],
                        ],
                    },
                    {
                        type: "text",
                        text: "Hai giới hạn thời gian nằm ở phần **Chỉnh sửa tin nhắn** và **Xóa tin nhắn** trên cùng trang. Người có quyền xóa mọi tin nhắn không bị giới hạn thời gian.",
                    },
                ],
            },
            {
                id: "chu-de",
                title: "Chủ đề",
                icon: "move",
                summary: "Ai được đổi tên, chuyển và đánh dấu xong chủ đề.",
                blocks: [
                    {type: "text", text: ORG_PERMISSIONS},
                    {
                        type: "table",
                        head: ["Quyền", "Mặc định"],
                        rows: [
                            [
                                "Ai có thể chỉnh sửa chủ đề trong bất kỳ nhóm nào",
                                "Mọi người",
                            ],
                            [
                                "Ai có thể di chuyển tin nhắn ra khỏi bất kỳ nhóm nào",
                                "Thành viên",
                            ],
                            [
                                "Ai có thể đánh dấu chủ đề là đã giải quyết",
                                "Mọi người",
                            ],
                            [
                                "Ai có thể cấu hình chủ đề trò chuyện chung cho từng nhóm",
                                "Thành viên (còn phải là quản trị viên của nhóm đó)",
                            ],
                        ],
                    },
                    {
                        type: "text",
                        text: "Người dưới điều hành viên chỉ chuyển được tin nhắn gửi trong vòng **7 ngày**.",
                    },
                    {
                        type: "tip",
                        text: "Để **Trợ lý** tự bật chủ đề cho một nhóm chỉ trò chuyện chung khi có việc đầu tiên, hãy lập một tổ chứa bot Trợ lý và chọn tổ đó ở quyền cấu hình chủ đề trò chuyện chung. Nếu thiếu quyền này, việc vẫn được tạo và quản trị viên được báo.",
                    },
                ],
            },
            {
                id: "tin-nhan-rieng",
                title: "Tin nhắn riêng và nhắc tên",
                icon: "at",
                summary: "Ai được nhắn riêng, nhắc cả nhóm và thấy mọi người.",
                blocks: [
                    {type: "text", text: ORG_PERMISSIONS},
                    {
                        type: "table",
                        head: ["Quyền", "Mặc định"],
                        rows: [
                            [
                                "Ai có thể bắt đầu cuộc trò chuyện tin nhắn riêng",
                                "Mọi người",
                            ],
                            [
                                "Ai có thể cho phép cuộc trò chuyện tin nhắn riêng",
                                "Mọi người",
                            ],
                            [
                                "Ai có thể thông báo cho nhiều người dùng bằng lượt nhắc ký tự đại diện",
                                "Quản trị viên",
                            ],
                            [
                                "Ai có thể xem tất cả người dùng khác trong tổ chức",
                                "Mọi người",
                            ],
                            ["Ai có thể dùng tóm tắt AI", "Mọi người"],
                            ["Ai có thể quản lý gói và thanh toán", "Quản trị viên"],
                        ],
                    },
                    {
                        type: "text",
                        text: "Một cuộc nhắn riêng chỉ được phép khi ít nhất một người trong đó thuộc nhóm **cho phép**.",
                    },
                ],
            },
        ],
    },
    {
        title: "Quyền của từng nhóm",
        topics: [
            {
                id: "quyen-nhom",
                title: "Quyền trong một nhóm",
                icon: "lock",
                summary: "Cộng thêm vào quyền của tổ chức cho riêng một nhóm.",
                blocks: [
                    {
                        type: "steps",
                        items: [
                            "Bấm **Cài đặt** → **Quản lý nhóm** (`/cai-dat/#channels/subscribed`).",
                            "Chọn nhóm, mở thẻ **Chung**, kéo xuống phần **Quyền của nhóm**.",
                            "Chọn vai trò, tổ hay từng người cho mỗi quyền, rồi bấm **Lưu thay đổi**.",
                        ],
                    },
                    {
                        type: "text",
                        text: "Quyền của nhóm **cộng thêm** vào quyền của tổ chức: chỉ cần một trong hai cho phép là được.",
                    },
                    {
                        type: "table",
                        head: ["Quyền", "Mặc định"],
                        rows: [
                            ["Ai có thể quản trị nhóm này", "Người tạo nhóm"],
                            ["Ai có thể thêm bất kỳ ai vào nhóm này", "Không ai"],
                            ["Ai có thể xóa bất kỳ ai khỏi nhóm này", "Quản trị viên"],
                            ["Ai có thể tham gia nhóm này (nhóm riêng tư)", "Không ai"],
                            ["Ai có thể bắt đầu chủ đề mới", "Mọi người"],
                            ["Ai có thể di chuyển tin nhắn trong nhóm này", "Không ai"],
                            ["Ai có thể di chuyển tin nhắn ra khỏi nhóm này", "Không ai"],
                            [
                                "Ai có thể đánh dấu chủ đề là đã giải quyết trong nhóm này",
                                "Không ai",
                            ],
                            ["Ai có thể xóa bất kỳ tin nhắn nào trong nhóm này", "Không ai"],
                            [
                                "Ai có thể xóa tin nhắn của chính họ trong nhóm này",
                                "Không ai",
                            ],
                            ["Ai có thể gửi tin nhắn", "Mọi người"],
                        ],
                    },
                    {
                        type: "tip",
                        text: "Nhóm chỉ để thông báo: đổi **Ai có thể gửi tin nhắn** sang **Quản trị viên**.",
                    },
                ],
            },
            {
                id: "rieng-tu",
                title: "Công khai hay riêng tư",
                icon: "eye",
                summary: "Ai thấy nhóm và các việc trong nhóm.",
                blocks: [
                    {
                        type: "list",
                        items: [
                            "**Công khai:** mọi người trừ khách đều thấy và tự vào được.",
                            "**Riêng tư:** chỉ người được thêm vào mới thấy.",
                            "**Công khai trên web:** cả người chưa đăng nhập cũng xem được.",
                        ],
                    },
                    {
                        type: "text",
                        text: "Đổi ở thẻ **Chung** của nhóm trong **Quản lý nhóm**. Cần là quản trị viên của nhóm. Khi tạo nhóm trong Uway Chat chỉ chọn được công khai hay riêng tư.",
                    },
                ],
            },
        ],
    },
    {
        title: "Quyền của tổ",
        topics: [
            {
                id: "quyen-to",
                title: "Quyền trong một tổ",
                icon: "users",
                summary: "Ai quản lý tổ, thêm bớt người và nhắc tên tổ.",
                blocks: [
                    {
                        type: "steps",
                        items: [
                            "Bấm **Cài đặt** → **Quản lý tổ** (`/cai-dat/#groups/your`).",
                            "Chọn tổ, mở thẻ **Quyền**.",
                            "Chọn người cho mỗi quyền rồi bấm **Lưu thay đổi**.",
                        ],
                    },
                    {
                        type: "table",
                        head: ["Quyền", "Mặc định"],
                        rows: [
                            ["Ai có thể quản lý tổ này", "Người tạo tổ"],
                            ["Ai có thể thêm thành viên vào tổ này", "Người tạo tổ"],
                            ["Ai có thể xóa thành viên khỏi tổ này", "Không ai"],
                            ["Ai có thể tham gia tổ này", "Không ai"],
                            ["Ai có thể rời tổ này", "Mọi người"],
                            ["Ai có thể nhắc đến tổ này", "Mọi người"],
                        ],
                    },
                    {
                        type: "text",
                        text: "Người có quyền **quản lý tất cả tổ** (mặc định chủ sở hữu) đổi được mọi tổ.",
                    },
                ],
            },
        ],
    },
    {
        title: "Việc và Trợ lý",
        topics: [
            {
                id: "viec",
                title: "Bảng việc và việc",
                icon: "kanban",
                summary: "Quyền với việc đi theo quyền xem nhóm.",
                blocks: [
                    {
                        type: "text",
                        text: "Không có quyền riêng cho Việc. Ai **xem được nhóm** thì xem được bảng việc của nhóm đó; người không xem được nhóm cũng không biết việc tồn tại.",
                    },
                    {
                        type: "table",
                        head: ["Thao tác", "Ai được làm"],
                        rows: [
                            ["Xem bảng việc, tạo việc", "Ai xem được nhóm"],
                            [
                                "Sửa, giao, đổi cột, đổi hạn",
                                "Ai xem được nhóm (người được giao cũng phải xem được nhóm)",
                            ],
                            [
                                "Hoàn thành hay mở lại việc",
                                "Người được giao, người tạo, hoặc điều hành viên trở lên",
                            ],
                            ["Bình luận", "Như gửi tin nhắn trong nhóm"],
                            ["Sửa bảng của nhóm đã lưu trữ", "Không ai (chỉ xem)"],
                        ],
                    },
                    {
                        type: "tip",
                        text: "Muốn giới hạn ai thấy việc của một bộ phận, hãy để nhóm đó **riêng tư**.",
                    },
                ],
            },
            {
                id: "trang-thai",
                title: "Trạng thái công việc",
                icon: "list",
                summary: "Chỉ điều hành viên trở lên được sửa.",
                blocks: [
                    {
                        type: "text",
                        text: "Vào **Cài đặt** → **Mở rộng** → **Trạng thái công việc** (`/moi/#cai-dat/trang-thai`). Mọi người xem được; chỉ điều hành viên trở lên thêm, sửa, sắp xếp và xóa được. Bốn trạng thái gốc không đổi được.",
                    },
                ],
            },
            {
                id: "ai",
                title: "Cài đặt AI và Trợ lý",
                icon: "settings",
                summary: "Chỉ chủ sở hữu và quản trị viên được đổi.",
                blocks: [
                    {
                        type: "text",
                        text: "Vào **Cài đặt** → **Mở rộng** → **Cài đặt AI** (`/moi/#cai-dat/ai`). Người khác chỉ xem được.",
                    },
                    {
                        type: "text",
                        text: "**Trợ lý** làm việc bằng quyền của chính người đang nói chuyện với nó: nó không làm được gì mà người đó không được làm.",
                    },
                    {
                        type: "text",
                        text: "**Thông báo của Việc** trong menu cài đặt là cài đặt riêng của từng người.",
                    },
                ],
            },
        ],
    },
];
