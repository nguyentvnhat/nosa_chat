type ParamValue = string | number | boolean | object;

function get_csrf_token(): string {
    const input = document.querySelector<HTMLInputElement>('input[name="csrfmiddlewaretoken"]');
    return input?.value ?? "";
}

function encode_params(params: Record<string, ParamValue>): URLSearchParams {
    const search = new URLSearchParams();
    for (const [key, value] of Object.entries(params)) {
        search.set(key, typeof value === "string" ? value : JSON.stringify(value));
    }
    return search;
}

export class ApiError extends Error {
    status: number;
    data: unknown;

    constructor(status: number, data: unknown) {
        super(`${status} ${JSON.stringify(data)}`);
        this.status = status;
        this.data = data;
    }
}

async function parse_response(response: Response): Promise<unknown> {
    const data: unknown = await response.json();
    if (!response.ok) {
        throw new ApiError(response.status, data);
    }
    return data;
}

export async function api_get(
    path: string,
    params: Record<string, ParamValue> = {},
    signal?: AbortSignal,
): Promise<unknown> {
    const response = await fetch(
        `/json/${path}?${encode_params(params).toString()}`,
        signal && {signal},
    );
    return parse_response(response);
}

export async function api_post(
    path: string,
    params: Record<string, ParamValue> = {},
): Promise<unknown> {
    const response = await fetch(`/json/${path}`, {
        method: "POST",
        headers: {"X-CSRFToken": get_csrf_token()},
        body: encode_params(params),
    });
    return parse_response(response);
}
