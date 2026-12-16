// First, so that every bundle loads the shared colors in the same
// order relative to its other styles.
import "../../styles/uway_theme.css";
import "@fontsource/be-vietnam-pro/400.css";
import "@fontsource/be-vietnam-pro/500.css";
import "@fontsource/be-vietnam-pro/600.css";
import "@fontsource/be-vietnam-pro/700.css";
import "../../styles/moi.css";
import "../../styles/huong_dan.css";

import {createRoot} from "react-dom/client";

import {Guide} from "../huong_dan/Guide.tsx";

import {groups} from "./content.ts";

document.documentElement.lang = "vi";
createRoot(document.querySelector("#phan-quyen-root")!).render(
    <Guide
        groups={groups}
        title="Phân quyền"
        intro="Mỗi mục bên trái là một nhóm quyền: quyền đó cho phép làm gì, mặc định ai có, và vào đâu để đổi. Trang này chỉ quản trị viên mở được."
    />,
);
