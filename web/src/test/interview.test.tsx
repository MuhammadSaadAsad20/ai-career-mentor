import { screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { evaluation, failure, held, interview, openApp, question } from "./server";

const ANSWER = "POST /interviews/1/questions/101/answer";
const answered = (value: ReturnType<typeof evaluation> | null = evaluation()) =>
  interview({ questions: [question(1, { text: "My answer", evaluation: value }), ...[2, 3, 4, 5].map((n) => question(n))] });

test("starting an interview opens its first question", async () => {
  const { user, sent, address } = openApp("/interviews/new", {
    "POST /interviews": { status: 201, body: interview() },
    "GET /interviews/1": { body: interview() },
  });
  await user.type(await screen.findByLabelText("Which role are you preparing for?"), "Backend engineer");
  await user.type(screen.getByLabelText("Years of experience"), "3");
  await user.click(screen.getByRole("button", { name: "Start interview" }));
  expect(await screen.findByText("Question text 1?")).toBeVisible();
  expect(address()).toBe("/interviews/1");
  expect(sent("POST /interviews")[0]).toMatchObject({
    body: { role: "Backend engineer", experience: 3, difficulty: null },
    csrf: "csrf-1",
  });
});

test("the daily limit is explained with the time it ends, and the form keeps its text", async () => {
  const { user } = openApp("/interviews/new", {
    "POST /interviews": failure(429, "interview_limit", "You have started three interviews in the last 24 hours.", {
      retry_at: "2026-12-31T15:30:00Z",
    }),
  });
  await user.type(await screen.findByLabelText("Which role are you preparing for?"), "Backend engineer");
  await user.type(screen.getByLabelText("Years of experience"), "3");
  await user.click(screen.getByRole("button", { name: "Start interview" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(/three interviews.*You can try again on \w+/);
  expect(screen.getByLabelText("Which role are you preparing for?")).toHaveValue("Backend engineer");
});

test("submitting an answer shows its feedback and stays on the question", async () => {
  const reply = held<{ body: unknown }>();
  const { user, sent } = openApp("/interviews/1", {
    "GET /interviews/1": { body: interview() },
    "GET /interviews?limit=20&offset=0": { body: { items: [], total: 0, limit: 20, offset: 0 } },
    [ANSWER]: () => reply.promise,
  });
  const box = await screen.findByLabelText("Your answer");
  await user.type(box, "My answer");
  await user.click(screen.getByRole("button", { name: "Submit final answer" }));

  expect(await screen.findByRole("button", { name: "Evaluating…" })).toBeDisabled();
  expect(box).toHaveAttribute("readonly");
  reply.release({ body: answered() });

  const feedback = await screen.findByRole("region", { name: "Feedback" });
  expect(feedback).toHaveFocus();
  expect(within(feedback).getByText("Give an example.")).toBeVisible();
  expect(screen.getByRole("heading", { name: /Question 1 of 5/ })).toBeVisible();
  expect(sent(ANSWER)).toHaveLength(1);
  expect(sent(ANSWER)[0]?.body).toEqual({ answer_text: "My answer" });
  expect(localStorage.getItem("draft:101")).toBeNull();

  await user.click(screen.getByRole("button", { name: "Go to question 2" }));
  expect(screen.getByText("Question text 2?")).toBeVisible();
});

test("an empty answer is not sent", async () => {
  const { user, sent } = openApp("/interviews/1", { "GET /interviews/1": { body: interview() } });
  await user.type(await screen.findByLabelText("Your answer"), "   ");
  await user.click(screen.getByRole("button", { name: "Submit final answer" }));
  expect(sent(ANSWER)).toHaveLength(0);
});

test("a failed submission keeps the text and the draft", async () => {
  const { user } = openApp("/interviews/1", {
    "GET /interviews/1": { body: interview() },
    [ANSWER]: () => Promise.reject(new TypeError("Failed to fetch")),
  });
  await user.type(await screen.findByLabelText("Your answer"), "My answer");
  await user.click(screen.getByRole("button", { name: "Submit final answer" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("The server can’t be reached.");
  expect(screen.getByLabelText("Your answer")).toHaveValue("My answer");
  expect(localStorage.getItem("draft:101")).toBe("My answer");
});

test("each question has its own draft, which survives a reload", async () => {
  const server = { "GET /interviews/1": { body: interview() } };
  const first = openApp("/interviews/1", server);
  await first.user.type(await screen.findByLabelText("Your answer"), "Half an answer");
  await first.user.click(screen.getByRole("button", { name: /Question 2/ }));
  expect(screen.getByLabelText("Your answer")).toHaveValue("");
  first.unmount();

  openApp("/interviews/1?question=1", server);
  expect(await screen.findByLabelText("Your answer")).toHaveValue("Half an answer");
});

test("an answer without feedback can be evaluated again", async () => {
  const { user } = openApp("/interviews/1?question=1", {
    "GET /interviews/1": { body: answered(null) },
    "POST /interviews/1/questions/101/evaluation": { body: answered() },
  });
  expect(await screen.findByText(/Your answer is saved, but it has no feedback yet/)).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Try the evaluation again" }));
  expect(await screen.findByRole("region", { name: "Feedback" })).toBeVisible();
});

test("the last feedback stays until the candidate asks for the results", async () => {
  const done = [1, 2, 3, 4].map((n) => question(n, { text: "Old", evaluation: evaluation() }));
  const last = "POST /interviews/1/questions/105/answer";
  const { user } = openApp("/interviews/1", {
    "GET /interviews/1": { body: interview({ questions: [...done, question(5)] }) },
    [last]: {
      body: interview({
        status: "completed",
        overall_score: 6.5,
        questions: [...done, question(5, { text: "Last", evaluation: evaluation({ improvements: ["Last tip."] }) })],
      }),
    },
  });
  await user.type(await screen.findByLabelText("Your answer"), "Last");
  await user.click(screen.getByRole("button", { name: "Submit final answer" }));
  expect(await screen.findByText("Last tip.")).toBeVisible();
  expect(screen.queryByText("Average for each category")).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "See your results" }));
  expect(await screen.findByText("Average for each category")).toBeVisible();
});

test("ending early scores the answered questions", async () => {
  const skipped = [2, 3, 4, 5].map((n) => ({ ...question(n), skipped: true, status: "skipped" as const }));
  const { user } = openApp("/interviews/1", {
    "GET /interviews/1": { body: answered() },
    "POST /interviews/1/end": {
      body: interview({
        status: "completed",
        overall_score: 6.5,
        questions: [question(1, { text: "My answer", evaluation: evaluation() }), ...skipped],
      }),
    },
  });
  await user.click((await screen.findAllByRole("button", { name: "End interview" }))[0]!);
  expect(screen.getByRole("dialog")).toHaveTextContent("Your score will come from the one question you answered.");
  await user.click(screen.getByRole("button", { name: "End and score" }));
  const result = await screen.findByRole("region", { name: "Overall result" });
  expect(result).toHaveTextContent("6.5 out of 10");
  expect(result).toHaveTextContent("Depth was your lowest category");
  expect(result).toHaveTextContent("4 skipped questions do not count.");
});

test("an interview without answers can only be discarded", async () => {
  const { user, sent, address } = openApp("/interviews/1", {
    "GET /interviews/1": { body: interview() },
    "POST /interviews/1/cancel": { body: interview({ status: "cancelled" }) },
    "GET /interviews?limit=20&offset=0": {
      body: { items: [interview({ status: "cancelled" })], total: 1, limit: 20, offset: 0 },
    },
  });
  await user.click((await screen.findAllByRole("button", { name: "End interview" }))[0]!);
  expect(screen.queryByRole("button", { name: "End and score" })).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Discard" }));
  await waitFor(() => expect(address()).toBe("/interviews"));
  expect(sent("POST /interviews/1/cancel")).toHaveLength(1);
  expect(await screen.findByText("No score")).toBeVisible();
});

test("text from candidates and the evaluator is shown as text, never as HTML", async () => {
  const attack = "<img src=x onerror=alert(1)>";
  const { container } = openApp("/interviews/1", {
    "GET /interviews/1": {
      body: interview({
        status: "completed",
        overall_score: 6.5,
        role: attack,
        questions: [question(1, { text: attack, evaluation: evaluation({ strengths: [attack], better_answer: attack }) })],
      }),
    },
  });
  expect(await screen.findByRole("heading", { level: 1, name: attack })).toBeVisible();
  expect(screen.getAllByText(attack).length).toBeGreaterThan(2);
  expect(container.querySelector("img[src=x], [onerror]")).toBeNull();
});

test("somebody else's interview looks like one that does not exist", async () => {
  openApp("/interviews/9", { "GET /interviews/9": failure(404, "not_found", "Interview not found.") });
  expect(await screen.findByRole("heading", { name: "This page does not exist" })).toBeVisible();
});
