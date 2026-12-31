/** Opens the whole app on one address, with a stand-in for the server behind `fetch`. */

import { render } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter } from "react-router";
import { RouterProvider } from "react-router/dom";
import { vi } from "vitest";
import { Providers, routes } from "../App";
import type { Evaluation, Interview, Question } from "../api";
import { createQueryClient } from "../queries";

interface Call {
  route: string;
  body: unknown;
  csrf: string | null;
}
type Reply = { status?: number; body?: unknown };
type Handler = Reply | ((call: Call) => Reply | Promise<Reply>);

export const ACCOUNT = { name: "Sam", email: "sam@example.com", csrf_token: "csrf-1" };
const NO_PROGRESS = { scored: [], interviews_left_today: 3, new_day_at: "2027-01-01T00:00:00Z" };
export const LOGGED_OUT = failure(401, "not_logged_in", "Log in to continue.");

export function failure(status: number, code: string, message: string, extra: object = {}): Reply {
  return { status, body: { error: { code, message, ...extra } } };
}

/** `server` maps "METHOD /path" to a reply. A request that is not in it fails the test. */
export function openApp(path: string, server: Record<string, Handler> = {}) {
  const calls: Call[] = [];
  const unexpected: string[] = [];
  const handlers: Record<string, Handler> = {
    "GET /account": { body: ACCOUNT },
    "GET /interviews/progress": { body: NO_PROGRESS },
    "GET /site": { body: { contact_email: "hello@example.com" } },
    ...server,
  };
  vi.stubGlobal("fetch", async (url: string, init: RequestInit = {}) => {
    const route = `${init.method} ${url.replace("/api/v1", "")}`;
    const call = {
      route,
      body: init.body ? JSON.parse(String(init.body)) : undefined,
      csrf: new Headers(init.headers).get("X-CSRF-Token"),
    };
    calls.push(call);
    const handler = handlers[route];
    if (!handler) {
      unexpected.push(route);
      throw new Error(`No reply for ${route}`);
    }
    const { status = 200, body } = typeof handler === "function" ? await handler(call) : handler;
    return new Response(status === 204 ? null : JSON.stringify(body), { status });
  });
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  const view = render(
    <Providers client={createQueryClient()}>
      <RouterProvider router={router} />
    </Providers>,
  );
  const sent = (route: string) => calls.filter((call) => call.route === route);
  const address = () => router.state.location.pathname + router.state.location.search;
  return { ...view, user: userEvent.setup(), handlers, sent, address, unexpected };
}

/** A promise that the test settles, to look at the page while a request is running. */
export function held<T>() {
  let release!: (value: T) => void;
  const promise = new Promise<T>((resolve) => (release = resolve));
  return { promise, release };
}

export function evaluation(changes: Partial<Evaluation> = {}): Evaluation {
  return {
    score: 6.5,
    technical_correctness: 7,
    completeness: 6,
    relevance: 8,
    depth: 4,
    clarity: 7,
    evaluator_certainty: "high",
    strengths: ["Names a trade-off."],
    improvements: ["Give an example."],
    better_answer: "A stronger answer.",
    ...changes,
  };
}

export function question(number: number, answer?: { text: string; evaluation: Evaluation | null }): Question {
  return {
    id: 100 + number,
    question_number: number,
    question_text: `Question text ${number}?`,
    skipped: false,
    answer: answer ? { answer_text: answer.text, evaluation: answer.evaluation } : null,
    status: !answer ? "unanswered" : answer.evaluation ? "evaluated" : "pending_evaluation",
  };
}

export function interview(changes: Partial<Interview> = {}): Interview {
  return {
    id: 1,
    role: "Backend engineer",
    experience: 3,
    level: "Intermediate",
    difficulty: "Medium",
    status: "in_progress",
    rubric_version: 1,
    overall_score: null,
    legacy_score: null,
    question_scores: [null, null, null, null, null],
    created_at: "2026-12-30T10:00:00Z",
    questions: [1, 2, 3, 4, 5].map((number) => question(number)),
    ...changes,
  };
}
