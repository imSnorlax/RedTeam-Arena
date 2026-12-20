export type Role = "owner" | "analyst" | "viewer";
export interface Workspace {
  workspace_id: string;
  role: Role;
}
export interface Profile {
  id: string;
  email: string;
  workspaces: Workspace[];
}
export interface Scope {
  id: string;
  method: string;
  path: string;
  authorized_by: string;
  authorization_ref: string;
  valid_from: string;
  valid_until: string;
  target_id?: string;
  origin?: string;
  revoked_at?: string | null;
}
export interface Target {
  id: string;
  workspace_id: string;
  owner_id: string;
  name: string;
  base_url: string;
  description: string;
  environment: string;
  status: "active" | "suspended" | "archived";
  created_at: string;
  updated_at: string;
  authorized_scope: Scope[];
}
export interface Assessment {
  id: string;
  scope_id: string;
  created_by: string;
  purpose: string;
  created_at: string;
  closed_at: string | null;
  closed_by: string | null;
  scope: Scope;
}
export interface Finding {
  id: string;
  assessment_id: string;
  title: string;
  description: string;
  remediation_recommendation: string;
  severity: string;
  cvss_score: number | null;
  owasp_category: string | null;
  cwe: string | null;
  affected_endpoint: string;
  verification_status: string;
  remediation_status: string;
  created_at: string;
  evidence: { id: string; source: string; excerpt: string; created_at: string }[];
}
export interface Validation {
  id: string;
  verdict: string;
  expected: string;
  observed: string;
  evidence: string;
  reviewed_by: string;
  created_at: string;
}
export interface ReportEdition {
  id: string;
  assessment_id: string;
  edition: number;
  created_at: string;
  target: string;
  pdf_available: boolean;
}
export interface Analytics {
  vulnerability_distribution: Record<string, number>;
  owasp_categories: Record<string, number>;
  remediation_rate: number;
  assessment_history: {
    assessment_id: string;
    date: string;
    total: number;
    severity: Record<string, number>;
  }[];
  frequently_affected_endpoints: Record<string, number>;
}
export interface TrainingScenario {
  id: string;
  title: string;
  mode: string;
  [key: string]: unknown;
}
export interface TrainingIntegration {
  target_id: string;
  provider: string;
  status: string;
  application: Record<string, unknown>;
  scenario_count: number;
  scenarios: TrainingScenario[];
  last_error: string | null;
  last_checked_at: string | null;
  last_synced_at: string | null;
  reset_generation: number | null;
  reset_at: string | null;
}
export interface ZapScan {
  id: string;
  assessment_id: string;
  target_id: string;
  status: string;
  target_url: string;
  findings_imported: number;
  zap_version: string | null;
  error_message: string | null;
  created_at: string;
}
export interface Page<T> {
  items: T[];
  offset: number;
  limit: number;
  total: number;
}
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

const TOKEN_KEY = "arena_access_token";
export const savedToken = () => sessionStorage.getItem(TOKEN_KEY);
export const saveToken = (token: string | null) =>
  token ? sessionStorage.setItem(TOKEN_KEY, token) : sessionStorage.removeItem(TOKEN_KEY);

export async function api<T>(
  path: string,
  options: { method?: string; body?: unknown; auth?: boolean } = {},
): Promise<T> {
  const headers = new Headers({ Accept: "application/json" });
  if (options.body !== undefined) headers.set("Content-Type", "application/json");
  const token = savedToken();
  if (options.auth !== false && token) headers.set("Authorization", `Bearer ${token}`);
  const analysis = path.endsWith("/assistant/analyze");
  const timed = analysis || path.endsWith("/assistant/status") || path === "/me" || path.startsWith("/auth/");
  const controller = new AbortController();
  const timer = timed ? setTimeout(() => controller.abort(), analysis ? 60000 : 20000) : undefined;
  let response: Response;
  let result: { detail?: string | { msg?: string }[] } | null;
  try {
    response = await fetch(`/api/v1${path}`, {
      method: options.method ?? "GET",
      headers,
      signal: controller.signal,
      ...(options.body !== undefined ? { body: JSON.stringify(options.body) } : {}),
    });
    if (response.status === 204) return undefined as T;
    result = await response.json().catch((error) => {
      if (controller.signal.aborted) throw error;
      return null;
    });
  } catch {
    if (controller.signal.aborted)
      throw new ApiError("Arena timed out. Check the connection and refresh.", 408);
    throw new ApiError("The Arena API is unreachable. Start the backend and refresh the page.", 0);
  } finally {
    clearTimeout(timer);
  }
  if (result === null && (response.ok || response.status >= 500)) {
    throw new ApiError("No JSON response from Arena. Check the backend and the frontend API proxy.", 0);
  }
  if (!response.ok) {
    const detail = Array.isArray(result?.detail)
      ? result.detail
          .map((e) => e.msg)
          .filter(Boolean)
          .join(" · ")
      : result?.detail;
    throw new ApiError(detail || `Request failed (${response.status}).`, response.status);
  }
  return result as T;
}

export async function upload<T>(path: string, file: File): Promise<T> {
  const headers = new Headers({ Accept: "application/json" });
  const token = savedToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch(`/api/v1${path}`, {
    method: "POST",
    headers,
    body: (() => {
      const data = new FormData();
      data.append("report", file);
      return data;
    })(),
  });
  const result = await response.json().catch(() => null);
  if (!response.ok)
    throw new ApiError(result?.detail || `Request failed (${response.status}).`, response.status);
  return result as T;
}
export async function download(path: string, filename: string) {
  const headers = new Headers();
  const token = savedToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch(`/api/v1${path}`, { headers });
  if (!response.ok) {
    const result = await response.json().catch(() => null);
    throw new ApiError(result?.detail || `Request failed (${response.status}).`, response.status);
  }
  const blob = await response.blob();
  const href = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = href;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(href);
}

export function scopeError(url: string, base: string, method: string, path: string, until: string) {
  let entered: URL;
  let origin: URL;
  try {
    entered = new URL(url);
    origin = new URL(base);
  } catch {
    return "Use a complete HTTP or HTTPS address.";
  }
  if (entered.origin !== origin.origin) return "This address is outside the target’s authorized origin.";
  if (entered.search || entered.hash || entered.username || entered.password)
    return "Remove query strings, fragments, and credentials from the address.";
  const now = Date.now();
  if (Date.parse(until) <= now) return "The authorization window for this endpoint has expired.";
  if (path !== entered.pathname || method.length === 0)
    return "The selected endpoint must exactly match an authorized path and method.";
  return null;
}
