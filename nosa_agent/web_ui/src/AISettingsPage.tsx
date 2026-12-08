import {useEffect, useState} from "react";

import type {AIMode, AIProvider, AISettings, AISettingsChanges} from "./api";
import {
    ApiError,
    get_ai_settings,
    put_ai_settings,
    test_ai_settings,
} from "./api";

const MODES: {value: AIMode; label: string; hint: string}[] = [
    {
        value: "off",
        label: "Tắt",
        hint: "Trợ lý và ứng dụng Việc vẫn chạy đầy đủ, chỉ không có tính năng AI.",
    },
    {
        value: "local",
        label: "Nội bộ",
        hint: "Model chạy trên máy chủ của doanh nghiệp (Ollama, vLLM…). Dữ liệu không ra ngoài.",
    },
    {
        value: "cloud",
        label: "Cloud",
        hint: "Gửi nội dung đến nhà cung cấp AI bên ngoài (OpenAI, Gemini, Claude…).",
    },
];

const PROVIDERS: {value: AIProvider; label: string; base_url: string}[] = [
    {
        value: "openai",
        label: "Tương thích OpenAI (OpenAI, Gemini, DeepSeek, Ollama, vLLM…)",
        base_url: "https://api.openai.com/v1",
    },
    {
        value: "anthropic",
        label: "Anthropic (Claude)",
        base_url: "https://api.anthropic.com",
    },
];

const DEFAULT_BASE_URLS = new Set(
    PROVIDERS.map((provider) => provider.base_url),
);

const MODE_LABELS = new Map(MODES.map((mode) => [mode.value, mode.label]));

export type Form = {
    mode: AIMode;
    provider: AIProvider;
    base_url: string;
    model: string;
    // What the admin typed; empty keeps the saved key.
    api_key: string;
    remove_api_key: boolean;
    cloud_consent: boolean;
};

function form_of(settings: AISettings): Form {
    return {
        mode: settings.mode,
        provider: settings.provider,
        base_url: settings.base_url ?? "",
        model: settings.model,
        api_key: "",
        remove_api_key: false,
        cloud_consent: settings.cloud_consent,
    };
}

function changes_of(form: Form): AISettingsChanges {
    let api_key: string | null = null;
    if (form.api_key.trim() !== "") {
        api_key = form.api_key.trim();
    } else if (form.remove_api_key) {
        api_key = "";
    }
    return {
        mode: form.mode,
        provider: form.provider,
        base_url: form.base_url.trim(),
        model: form.model.trim(),
        api_key,
        cloud_consent: form.cloud_consent,
    };
}

/** Mirrors AISettings.check on the server, in Vietnamese. */
export function form_problem(
    form: Form,
    has_saved_key: boolean,
): string | null {
    if (form.mode === "off") return null;
    if (!/^https?:\/\//.test(form.base_url.trim())) {
        return "Base URL phải bắt đầu bằng http:// hoặc https://.";
    }
    if (form.model.trim() === "") {
        return "Hãy nhập tên model.";
    }
    if (form.mode === "cloud") {
        if (!form.cloud_consent) {
            return "Chế độ Cloud cần xác nhận khách hàng đã đồng ý bằng văn bản.";
        }
        const has_key =
            form.api_key.trim() !== "" ||
            (has_saved_key && !form.remove_api_key);
        if (!has_key) {
            return "Chế độ Cloud cần API key.";
        }
    }
    return null;
}

function AIStatus({settings}: {settings: AISettings}) {
    return (
        <div className="ai-settings">
            <h1>Cài đặt AI</h1>
            <p>
                {settings.mode === "off"
                    ? "AI đang tắt. Mọi tính năng vẫn dùng được, chỉ không có gợi ý và tóm tắt bằng AI."
                    : `AI đang bật (${MODE_LABELS.get(settings.mode)}, model ${settings.model}).`}
            </p>
            <p className="hint">
                Chỉ chủ sở hữu và quản trị viên của tổ chức đổi được cài đặt
                này.
            </p>
        </div>
    );
}

/** The organization's AI provider, model and key (E3-T01, ADR-016). */
export function AISettingsPage() {
    const [settings, set_settings] = useState<AISettings | null>(null);
    const [form, set_form] = useState<Form | null>(null);
    const [error, set_error] = useState("");
    const [status, set_status] = useState<{ok: boolean; text: string} | null>(
        null,
    );
    const [busy, set_busy] = useState(false);

    useEffect(() => {
        get_ai_settings().then(
            (loaded) => {
                set_settings(loaded);
                set_form(form_of(loaded));
            },
            (error: unknown) => {
                set_error(
                    error instanceof ApiError &&
                        error.code === "AI_SETTINGS_UNREADABLE"
                        ? "Không đọc được API key đã lưu: khóa bí mật NOSA_SECRET_KEY trên máy chủ đã đổi. Hãy báo người quản trị máy chủ."
                        : "Không tải được cài đặt AI.",
                );
            },
        );
    }, []);

    if (error) return <p className="page-error">{error}</p>;
    if (settings === null || form === null) {
        return <p className="loading">Đang tải…</p>;
    }
    if (!settings.can_edit) return <AIStatus settings={settings} />;

    const has_saved_key = settings.api_key_hint !== null;
    const problem = form_problem(form, has_saved_key);
    const needs_key_storage =
        form.api_key.trim() !== "" && !settings.can_save_api_key;

    function update(changes: Partial<Form>): void {
        set_form({...form!, ...changes});
        set_status(null);
    }

    function choose_mode(mode: AIMode): void {
        // A cloud provider's address is known; a local one is not.
        const base_url =
            mode === "cloud" && form!.base_url.trim() === ""
                ? PROVIDERS.find((option) => option.value === form!.provider)!
                      .base_url
                : form!.base_url;
        update({mode, base_url});
    }

    function choose_provider(provider: AIProvider): void {
        const base_url = form!.base_url.trim();
        update({
            provider,
            // Keep a URL the admin typed; replace another provider's default.
            base_url:
                base_url === "" || DEFAULT_BASE_URLS.has(base_url)
                    ? PROVIDERS.find((option) => option.value === provider)!
                          .base_url
                    : form!.base_url,
        });
    }

    async function save(): Promise<void> {
        set_busy(true);
        try {
            const saved = await put_ai_settings(changes_of(form!));
            set_settings(saved);
            set_form(form_of(saved));
            set_status({
                ok: true,
                text: "Đã lưu. Cài đặt áp dụng cho cả tổ chức.",
            });
        } catch (error) {
            set_status({
                ok: false,
                text:
                    error instanceof ApiError
                        ? error.msg_vi()
                        : "Không lưu được. Hãy thử lại.",
            });
        } finally {
            set_busy(false);
        }
    }

    async function test(): Promise<void> {
        set_busy(true);
        set_status({ok: true, text: "Đang kiểm tra…"});
        try {
            const result = await test_ai_settings(changes_of(form!));
            set_status(
                result.ok
                    ? {
                          ok: true,
                          text: `Kết nối được. Model trả lời: "${result.msg}"`,
                      }
                    : {ok: false, text: `Không kết nối được: ${result.msg}`},
            );
        } catch (error) {
            set_status({
                ok: false,
                text:
                    error instanceof ApiError
                        ? error.msg_vi()
                        : "Không kiểm tra được. Hãy thử lại.",
            });
        } finally {
            set_busy(false);
        }
    }

    return (
        <form
            className="ai-settings"
            onSubmit={(event) => {
                event.preventDefault();
                void save();
            }}
        >
            <h1>Cài đặt AI</h1>
            <p className="hint">
                Một cài đặt chung cho cả tổ chức. AI chỉ bổ sung cho các tính
                năng sẵn có: khi AI tắt hoặc lỗi, Trợ lý và ứng dụng Việc vẫn
                chạy bình thường.
            </p>

            <fieldset>
                <legend>Chế độ</legend>
                {MODES.map((option) => (
                    <label key={option.value} className="choice">
                        <input
                            type="radio"
                            name="ai-mode"
                            value={option.value}
                            checked={form.mode === option.value}
                            onChange={() => {
                                choose_mode(option.value);
                            }}
                        />
                        <span>
                            <strong>{option.label}</strong>
                            <span className="hint">{option.hint}</span>
                        </span>
                    </label>
                ))}
            </fieldset>

            {form.mode !== "off" && (
                <>
                    <label className="field">
                        <span>Kiểu API</span>
                        <select
                            value={form.provider}
                            onChange={(event) => {
                                choose_provider(
                                    event.target.value as AIProvider,
                                );
                            }}
                        >
                            {PROVIDERS.map((option) => (
                                <option key={option.value} value={option.value}>
                                    {option.label}
                                </option>
                            ))}
                        </select>
                    </label>
                    <label className="field">
                        <span>Base URL</span>
                        <input
                            type="url"
                            value={form.base_url}
                            placeholder={
                                form.mode === "local"
                                    ? "http://localhost:11434/v1"
                                    : PROVIDERS.find(
                                          (option) =>
                                              option.value === form.provider,
                                      )!.base_url
                            }
                            spellCheck={false}
                            onChange={(event) => {
                                update({base_url: event.target.value});
                            }}
                        />
                    </label>
                    <label className="field">
                        <span>Model</span>
                        <input
                            type="text"
                            value={form.model}
                            placeholder="Ví dụ: gpt-4o-mini, gemini-2.5-flash, qwen3:8b"
                            spellCheck={false}
                            onChange={(event) => {
                                update({model: event.target.value});
                            }}
                        />
                    </label>
                    <label className="field">
                        <span>
                            API key
                            {form.mode === "local" && (
                                <span className="hint"> (không bắt buộc)</span>
                            )}
                        </span>
                        <input
                            type="password"
                            value={form.api_key}
                            autoComplete="off"
                            placeholder={
                                has_saved_key && !form.remove_api_key
                                    ? `Đã lưu ${settings.api_key_hint}. Để trống để giữ nguyên.`
                                    : ""
                            }
                            onChange={(event) => {
                                update({api_key: event.target.value});
                            }}
                        />
                    </label>
                    {has_saved_key && (
                        <label className="choice">
                            <input
                                type="checkbox"
                                checked={form.remove_api_key}
                                onChange={(event) => {
                                    update({
                                        remove_api_key: event.target.checked,
                                    });
                                }}
                            />
                            <span>Xóa API key đã lưu</span>
                        </label>
                    )}
                    {needs_key_storage && (
                        <p className="ai-settings-warning">
                            Máy chủ chưa đặt NOSA_SECRET_KEY nên chưa lưu được
                            API key. Hãy báo người quản trị máy chủ.
                        </p>
                    )}
                    {form.mode === "cloud" && (
                        <label className="choice consent">
                            <input
                                type="checkbox"
                                checked={form.cloud_consent}
                                onChange={(event) => {
                                    update({
                                        cloud_consent: event.target.checked,
                                    });
                                }}
                            />
                            <span>
                                Khách hàng đã đồng ý bằng văn bản cho gửi nội
                                dung tin nhắn và công việc đến nhà cung cấp AI
                                bên ngoài.
                            </span>
                        </label>
                    )}
                </>
            )}

            {problem !== null && (
                <p className="ai-settings-problem">{problem}</p>
            )}
            <div className="ai-settings-actions">
                {form.mode !== "off" && (
                    <button
                        type="button"
                        disabled={busy || problem !== null}
                        onClick={() => {
                            void test();
                        }}
                    >
                        Kiểm tra kết nối
                    </button>
                )}
                <button
                    type="submit"
                    className="primary"
                    disabled={busy || problem !== null || needs_key_storage}
                >
                    Lưu
                </button>
            </div>
            <p
                className={`ai-settings-status${status?.ok === false ? " error" : ""}`}
                role="status"
            >
                {status?.text}
            </p>
        </form>
    );
}
