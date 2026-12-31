/** The only code that talks to the server. The types follow app/schemas.py. */

export type Difficulty = "Basic" | "Medium" | "Hard";
export type InterviewStatus = "in_progress" | "completed" | "cancelled";

export interface Account {
  name: string;
  email: string;
  csrf_token: string;
}

export interface Evaluation {
  score: number;
  technical_correctness: number;
  completeness: number;
  relevance: number;
  depth: number | null;
  clarity: number | null;
  evaluator_certainty: "low" | "medium" | "high" | null;
  strengths: string[];
  improvements: string[];
  better_answer: string;
}

export interface Question {
  id: number;
  question_number: number;
  question_text: string;
  skipped: boolean;
  answer: { answer_text: string; evaluation: Evaluation | null } | null;
  status: "unanswered" | "skipped" | "pending_evaluation" | "evaluated";
}

export interface InterviewSummary {
  id: number;
  role: string;
  experience: number;
  level: "Beginner" | "Intermediate" | "Advanced";
  difficulty: Difficulty;
  status: InterviewStatus;
  rubric_version: number | null;
  overall_score: number | null;
  legacy_score: number | null;
  /** In question order. */
  question_scores: (number | null)[];
  created_at: string;
}

export interface Interview extends InterviewSummary {
  questions: Question[];
}

export interface InterviewPage {
  items: InterviewSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface ScoredInterview {
  id: number;
  role: string;
  created_at: string;
  overall_score: number;
  technical_correctness: number;
  completeness: number;
  relevance: number;
  depth: number;
  clarity: number;
}

export interface Progress {
  /** The oldest first. */
  scored: ScoredInterview[];
  interviews_left_today: number;
  new_day_at: string;
}

export interface Filters {
  status: InterviewStatus | "";
  role: string;
}

export interface Site {
  contact_email: string | null;
}

interface ErrorBody {
  code: string;
  message: string;
  details?: { field: (string | number)[]; message: string }[];
  retry_at?: string;
}

const retryFormat = new Intl.DateTimeFormat(undefined, { weekday: "long", hour: "numeric", minute: "2-digit" });

export class ApiError extends Error {
  readonly code: string;
  /** Messages by field name. */
  readonly fields: Record<string, string>;

  constructor(body: ErrorBody) {
    super(body.retry_at ? `${body.message} You can try again on ${retryFormat.format(new Date(body.retry_at))}.` : body.message);
    this.code = body.code;
    this.fields = Object.fromEntries((body.details ?? []).map((item) => [String(item.field.at(-1)), `${item.message}.`]));
  }
}

let csrfToken: string | null = null;

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (method !== "GET" && csrfToken) headers["X-CSRF-Token"] = csrfToken;

  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError({
      code: "network",
      message: "The server can’t be reached. Check your connection, then try again.",
    });
  }
  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(
      data?.error ?? { code: "unknown", message: "The server had a problem. Wait a moment, then try again." },
    );
  }
  return data as T;
}

function remember(account: Account): Account {
  csrfToken = account.csrf_token;
  return account;
}

export const api = {
  /** Null while logged out. */
  async account(): Promise<Account | null> {
    try {
      return remember(await request<Account>("GET", "/account"));
    } catch (error) {
      if (error instanceof ApiError && error.code === "not_logged_in") {
        csrfToken = null;
        return null;
      }
      throw error;
    }
  },
  site: () => request<Site>("GET", "/site"),
  signUp: (body: { name: string; email: string; password: string }) => request("POST", "/auth/signup", body),
  confirmEmail: (token: string) => request("POST", "/auth/verify-email", { token }),
  resendCode: (email: string) => request("POST", "/auth/resend-verification", { email }),
  forgotPassword: (email: string) => request("POST", "/auth/forgot-password", { email }),
  resetPassword: (token: string, password: string) => request("POST", "/auth/reset-password", { token, password }),
  logIn: async (email: string, password: string) =>
    remember(await request<Account>("POST", "/auth/login", { email, password })),
  logOut: () => request<void>("POST", "/auth/logout"),
  deleteAccount: (password: string) => request<void>("DELETE", "/account", { password }),

  interviews: (limit: number, offset: number, { status, role }: Filters) => {
    const query = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (status) query.set("status", status);
    if (role) query.set("role", role);
    return request<InterviewPage>("GET", `/interviews?${query}`);
  },
  progress: () => request<Progress>("GET", "/interviews/progress"),
  interview: (id: number) => request<Interview>("GET", `/interviews/${id}`),
  createInterview: (body: { role: string; experience: number; difficulty: Difficulty | null }) =>
    request<Interview>("POST", "/interviews", body),
  answer: (id: number, questionId: number, text: string) =>
    request<Interview>("POST", `/interviews/${id}/questions/${questionId}/answer`, { answer_text: text }),
  retryEvaluation: (id: number, questionId: number) =>
    request<Interview>("POST", `/interviews/${id}/questions/${questionId}/evaluation`),
  endInterview: (id: number) => request<Interview>("POST", `/interviews/${id}/end`),
  cancelInterview: (id: number) => request<Interview>("POST", `/interviews/${id}/cancel`),
  deleteInterview: (id: number) => request<void>("DELETE", `/interviews/${id}`),
};
