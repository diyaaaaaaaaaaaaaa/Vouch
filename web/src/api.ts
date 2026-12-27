/* Talking to the hub. The operator token lives only in this variable: never stored. */
let token = "";

export class HubError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export const isOperator = () => token !== "";
export const forgetOperator = () => { token = ""; };

export async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  if (token) headers["Authorization"] = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetch(path, {
    method, headers, body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401) token = ""; // the hub restarted and forgot us
    throw new HubError(response.status, data.reason || `The hub answered ${response.status}.`);
  }
  return data as T;
}

export const get = <T,>(path: string) => request<T>("GET", path);
export const post = <T,>(path: string, body?: unknown) => request<T>("POST", path, body);

export async function enterAsOperator(): Promise<void> {
  token = (await post<{ token: string }>("/auth/demo-operator")).token;
}
