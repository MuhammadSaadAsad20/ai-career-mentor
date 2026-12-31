import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import type { ScoredInterview } from "../api";
import { Rings } from "../room/Room";
import { levelFor } from "../room/lights";
import { evaluation, interview, openApp, question } from "./server";

const list = (...items: ReturnType<typeof interview>[]) => ({
  body: { items, total: items.length, limit: 20, offset: 0 },
});
const FIRST_PAGE = "GET /interviews?limit=20&offset=0";
const scored = (id: number, score: number, depth: number): ScoredInterview => ({
  id,
  role: `Role ${id}`,
  created_at: `2026-12-${10 + id}T10:00:00Z`,
  overall_score: score,
  technical_correctness: 7,
  completeness: 6,
  relevance: 8,
  depth,
  clarity: 7,
});
const progress = (...items: ScoredInterview[]) => ({
  body: { scored: items, interviews_left_today: 1, new_day_at: "2027-01-01T00:00:00Z" },
});

test("the overview continues a running interview and says how many are left today", async () => {
  openApp("/interviews", {
    [FIRST_PAGE]: list(interview({ question_scores: [7, null, null, null, null] })),
    "GET /interviews/progress": progress(),
  });
  expect(await screen.findByRole("link", { name: "Continue interview" })).toHaveAttribute("href", "/interviews/1");
  expect(screen.getByText("1 of 5 answers have a score.")).toBeVisible();
  expect(await screen.findByText("You can start 1 more interview today.")).toBeVisible();
});

test("the overview names the weakest category and plots every scored interview", async () => {
  const { user } = openApp("/interviews", {
    [FIRST_PAGE]: list(interview({ status: "completed", overall_score: 6.5 })),
    "GET /interviews/progress": progress(scored(1, 5, 2), scored(2, 6.5, 4)),
  });
  expect(await screen.findByRole("heading", { name: "Practise next: depth" })).toBeVisible();
  expect(screen.getByRole("link", { name: /^Role 2.*: 6.5 out of 10$/ })).toHaveAttribute("href", "/interviews/2");
  await user.selectOptions(screen.getByLabelText("Show"), "Depth");
  expect(screen.getByRole("link", { name: /^Role 1.*: 2 out of 10$/ })).toBeInTheDocument();
  // The same numbers without the picture, the newest first.
  const rows = within(screen.getByRole("table", { hidden: true })).getAllByRole("row", { hidden: true });
  expect(rows[1]).toHaveTextContent(/^Role 2.*6.576847$/);
});

test("filters are sent to the server and kept in the address", async () => {
  const { user, address } = openApp("/interviews", {
    [FIRST_PAGE]: list(interview()),
    "GET /interviews?limit=20&offset=0&status=completed": list(),
    "GET /interviews?limit=20&offset=0&status=completed&role=C%2B%2B": list(interview({ role: "C++ developer" })),
  });
  await user.click(await screen.findByLabelText("Finished"));
  expect(await screen.findByText("No interview matches.")).toBeVisible();
  await user.type(screen.getByLabelText("Search by role"), "C++");
  expect(await screen.findByRole("link", { name: "C++ developer" })).toBeVisible();
  expect(address()).toBe("/interviews?status=completed&role=C%2B%2B");
});

test("Ctrl and Enter submit the answer, but Enter alone does not", async () => {
  const answered = interview({
    questions: [question(1, { text: "Two words", evaluation: evaluation() }), ...[2, 3, 4, 5].map((n) => question(n))],
  });
  const { user, sent } = openApp("/interviews/1", {
    "GET /interviews/1": { body: interview() },
    "POST /interviews/1/questions/101/answer": { body: answered },
  });
  await user.type(await screen.findByLabelText("Your answer"), "Two{Enter}words");
  expect(screen.getByText("2 words")).toBeVisible();
  expect(sent("POST /interviews/1/questions/101/answer")).toHaveLength(0);
  await user.keyboard("{Control>}{Enter}{/Control}");
  expect(await screen.findByRole("region", { name: "Feedback" })).toBeVisible();
  expect(sent("POST /interviews/1/questions/101/answer")[0]?.body).toEqual({ answer_text: "Two\nwords" });
});

test("a question is only read aloud by a voice on this device", async () => {
  const speech = Object.assign(new EventTarget(), { getVoices: vi.fn(), speak: vi.fn(), cancel: vi.fn() });
  const online = { lang: "en-US", localService: false };
  const local = { lang: "en-GB", localService: true };
  speech.getVoices.mockReturnValue([online]);
  vi.stubGlobal("speechSynthesis", speech);
  vi.stubGlobal(
    "SpeechSynthesisUtterance",
    class {
      constructor(readonly text: string) {}
    },
  );
  const { user } = openApp("/interviews/1", { "GET /interviews/1": { body: interview() } });
  await screen.findByLabelText("Your answer");
  expect(screen.queryByRole("button", { name: "Read the question aloud" })).toBeNull();

  speech.getVoices.mockReturnValue([online, local]);
  fireEvent(speech as unknown as Window, new Event("voiceschanged"));
  await user.click(await screen.findByRole("button", { name: "Read the question aloud" }));
  expect(speech.speak).toHaveBeenCalledWith(expect.objectContaining({ text: "Question text 1?", voice: local }));
  await user.click(screen.getByRole("button", { name: "Stop reading" }));
  await waitFor(() => expect(screen.getByRole("button", { name: "Read the question aloud" })).toBeVisible());
});

test("a better score gives more light, and no score gives none", () => {
  expect(levelFor(null)).toBe(0);
  const levels = [0, 2, 5, 8, 10].map(levelFor);
  expect(levels[0]).toBeGreaterThan(0);
  expect(levels).toEqual(levels.toSorted((a, b) => a - b));
  const { container } = render(<Rings scores={[10, null, 5, null, null]} />);
  const lit = [...container.querySelectorAll("ellipse")].map((ring) => ring.style.fill.match(/(\d+)%/)?.[1]);
  expect(lit).toEqual(["100", "0", "40", "0", "0"]);
});
