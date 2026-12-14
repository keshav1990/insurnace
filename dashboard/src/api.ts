export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

async function parse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    throw new ApiError(response.status, await response.text());
  }
  return (await response.json()) as T;
}

export async function getJson<T>(url: string): Promise<T> {
  return parse<T>(await fetch(url));
}

export async function postJson<T>(
  url: string,
  body: unknown,
  headers: Record<string, string> = {},
): Promise<T> {
  return parse<T>(
    await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...headers },
      body: JSON.stringify(body),
    }),
  );
}

export async function postForm<T>(
  url: string,
  body: FormData,
  headers: Record<string, string> = {},
): Promise<T> {
  return parse<T>(await fetch(url, { method: "POST", headers, body }));
}

export async function getWithToken<T>(url: string, token: string): Promise<T> {
  return parse<T>(
    await fetch(url, { headers: { Authorization: `Bearer ${token}` } }),
  );
}

/** The message in an error from the backend, or a general one. */
export function problem(error: unknown): string {
  const general = "Something went wrong. Please try again.";
  if (!(error instanceof ApiError)) return general;
  try {
    const { detail } = JSON.parse(error.message) as { detail?: unknown };
    return typeof detail === "string" ? detail : "Please check the form.";
  } catch {
    return general;
  }
}
