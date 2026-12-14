import type { Locale } from "@/lib/i18n/dictionaries";

export interface User {
  id: string;
  email: string;
  full_name: string;
  is_email_verified: boolean;
  locale: string;
}

export interface Company {
  id: string;
  name: string;
  company_type: string;
  ice: string | null;
  city: string | null;
  region: string | null;
}

export interface AuthResponse {
  user: User;
  company: Company | null;
}

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "";

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_BASE}/api/v1${path}`, {
    credentials: "include",
    headers: { "Content-Type": "application/json", ...options.headers },
    ...options,
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      detail = body.detail || detail;
    } catch {
      /* keep default */
    }
    throw new ApiError(detail, res.status);
  }
  return res.json() as Promise<T>;
}

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number
  ) {
    super(message);
  }
}

export const api = {
  register: (payload: {
    email: string;
    password: string;
    full_name: string;
    company_name: string;
    company_type: "company" | "individual";
    locale: Locale;
  }) => request<AuthResponse>("/auth/register", { method: "POST", body: JSON.stringify(payload) }),

  login: (email: string, password: string) =>
    request<AuthResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),

  logout: () => request<{ detail: string }>("/auth/logout", { method: "POST" }),

  me: () => request<AuthResponse>("/auth/me"),

  forgotPassword: (email: string) =>
    request<{ detail: string }>("/auth/password-reset/request", {
      method: "POST",
      body: JSON.stringify({ email }),
    }),

  resetPassword: (token: string, newPassword: string) =>
    request<{ detail: string }>("/auth/password-reset/confirm", {
      method: "POST",
      body: JSON.stringify({ token, new_password: newPassword }),
    }),
};
