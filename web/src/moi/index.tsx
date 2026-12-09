import "@fontsource/be-vietnam-pro/400.css";
import "@fontsource/be-vietnam-pro/500.css";
import "@fontsource/be-vietnam-pro/600.css";
import "@fontsource/be-vietnam-pro/700.css";
import "../../styles/app_variables.css";
import "../../styles/rendered_markdown.css";
import "../../styles/moi.css";

import {createRoot} from "react-dom/client";

import {App} from "./App.tsx";

createRoot(document.querySelector("#moi-root")!).render(<App />);
