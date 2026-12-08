import {describe, expect, it} from "vitest";

import type {Form} from "./AISettingsPage";
import {form_problem} from "./AISettingsPage";

const CLOUD: Form = {
    mode: "cloud",
    provider: "openai",
    base_url: "https://api.openai.com/v1",
    model: "gpt-test",
    api_key: "sk-new",
    remove_api_key: false,
    cloud_consent: true,
};

describe("form_problem", () => {
    it("accepts complete settings", () => {
        expect(form_problem(CLOUD, false)).toBeNull();
        expect(form_problem({...CLOUD, mode: "off", base_url: ""}, false)).toBeNull();
        expect(form_problem({...CLOUD, mode: "local", api_key: ""}, false)).toBeNull();
    });

    it("needs a base URL and a model", () => {
        expect(form_problem({...CLOUD, base_url: "api.openai.com"}, false)).toMatch("Base URL");
        expect(form_problem({...CLOUD, model: " "}, false)).toMatch("model");
    });

    it("needs consent and a key for cloud", () => {
        expect(form_problem({...CLOUD, cloud_consent: false}, false)).toMatch("đồng ý");
        expect(form_problem({...CLOUD, api_key: ""}, false)).toMatch("API key");
        expect(form_problem({...CLOUD, api_key: ""}, true)).toBeNull();
        expect(form_problem({...CLOUD, api_key: "", remove_api_key: true}, true)).toMatch(
            "API key",
        );
    });
});
