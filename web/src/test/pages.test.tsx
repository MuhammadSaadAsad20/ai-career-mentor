import { screen, waitFor, within } from "@testing-library/react";
import axe from "axe-core";
import { expect, test } from "vitest";
import { CATEGORIES, averageScores, scoreAnswer } from "../rubric";
import { LOGGED_OUT, evaluation, failure, interview, openApp, question } from "./server";

const LIST = "GET /interviews?limit=20&offset=0";
const page = (items: object[], total = items.length) => ({ body: { items, total, limit: 20, offset: 0 } });
const finished = interview({
  status: "completed",
  overall_score: 6.5,
  questions: [question(1, { text: "My answer", evaluation: evaluation() }), question(2, { text: "Late", evaluation: null })],
});

test("the history shows what became of each interview", async () => {
  openApp("/interviews", {
    [LIST]: page([
      interview({ id: 4, role: "Running" }),
      interview({ id: 3, role: "Scored", status: "completed", overall_score: 6.5 }),
      interview({ id: 2, role: "Imported", status: "completed", legacy_score: 7, rubric_version: null }),
      interview({ id: 1, role: "Discarded", status: "cancelled" }),
    ]),
  });
  const row = async (role: string) => (await screen.findByRole("link", { name: role })).closest("li")!;
  expect(await row("Running")).toHaveTextContent("In progress");
  expect(await row("Scored")).toHaveTextContent("6.5 out of 10");
  expect(await row("Imported")).toHaveTextContent("7 out of 10Older scoring");
  expect(await row("Discarded")).toHaveTextContent("No score");
});

test("a long history has pages", async () => {
  const { user, address } = openApp("/interviews", {
    [LIST]: page([interview({ role: "Newest" })], 21),
    "GET /interviews?limit=20&offset=20": page([interview({ role: "Oldest" })], 21),
  });
  await user.click(await screen.findByRole("link", { name: "Older" }));
  expect(await screen.findByRole("link", { name: "Oldest" })).toBeVisible();
  expect(address()).toBe("/interviews?page=2");
  expect(screen.queryByRole("link", { name: "Older" })).not.toBeInTheDocument();
});

test("deleting an interview asks first", async () => {
  const { user, sent, address } = openApp("/interviews/1", {
    "GET /interviews/1": { body: finished },
    "DELETE /interviews/1": { status: 204 },
    [LIST]: page([]),
  });
  await user.click(await screen.findByRole("button", { name: "Delete interview" }));
  expect(sent("DELETE /interviews/1")).toHaveLength(0);
  await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Delete interview" }));
  await waitFor(() => expect(address()).toBe("/interviews"));
  expect(sent("DELETE /interviews/1")).toHaveLength(1);
  expect(await screen.findByText("No interviews yet")).toBeVisible();
});

test("a server problem can be tried again", async () => {
  const { user, handlers } = openApp("/interviews", { [LIST]: failure(503, "busy", "The server is busy.") });
  expect(await screen.findByRole("alert")).toHaveTextContent("The server is busy.");
  handlers[LIST] = page([]);
  await user.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByText("No interviews yet")).toBeVisible();
});

test("the sample says that it was written by hand and needs no account", async () => {
  openApp("/sample", { "GET /account": failure(401, "not_logged_in", "Log in to continue.") });
  expect(await screen.findByRole("heading", { level: 1, name: "Sample interview" })).toBeVisible();
  expect(screen.getByText(/wrote this example by hand/)).toBeVisible();
});

test("averages leave out questions without an evaluation", () => {
  const averages = averageScores([
    question(1, { text: "a", evaluation: evaluation({ depth: 4 }) }),
    question(2, { text: "b", evaluation: evaluation({ depth: 9 }) }),
    question(3, { text: "c", evaluation: null }),
    question(4),
  ]);
  expect(averages.depth).toBe(6.5);
});

test("the examples are scored with the rubric's weights", () => {
  const scores = { technical_correctness: 7, completeness: 6, relevance: 8, depth: 4, clarity: 7 };
  expect(scoreAnswer(scores)).toBe(6.5);
  expect(CATEGORIES).toHaveLength(5);
});

test("the privacy page needs no account and says whom to ask", async () => {
  const { user, address } = openApp("/signup", { "GET /account": LOGGED_OUT });
  await user.click(await screen.findByRole("link", { name: "What we store" }));
  expect(address()).toBe("/privacy");
  expect(await screen.findByRole("link", { name: "hello@example.com" })).toHaveAttribute("href", "mailto:hello@example.com");
  expect(screen.getByText(/never confirmed: 7 days/)).toBeVisible();
  expect(within(screen.getByRole("contentinfo")).getByRole("link", { name: "Privacy" })).toHaveAttribute("href", "/privacy");
});

test("a copy without a contact address says so", async () => {
  openApp("/privacy", { "GET /site": { body: { contact_email: null } } });
  expect(await screen.findByText(/person who runs this copy/)).toBeVisible();
});

test.each(["/", "/sample", "/privacy", "/signup", "/login", "/interviews", "/interviews/new", "/interviews/1", "/interviews/2", "/settings"])(
  "%s has no accessibility problems that a program can find",
  async (path) => {
    const loggedOut = ["/signup", "/login"].includes(path);
    const { container } = openApp(path, {
      ...(loggedOut ? { "GET /account": failure(401, "not_logged_in", "Log in to continue.") } : {}),
      [LIST]: page([finished]),
      "GET /interviews/1": { body: finished },
      "GET /interviews/2": { body: interview({ id: 2 }) },
    });
    await screen.findByRole("heading", { level: 1 });
    // jsdom draws nothing, so contrast has to be checked in a browser.
    const { violations } = await axe.run(container, { rules: { "color-contrast": { enabled: false } } });
    expect(violations.map((violation) => `${violation.id}: ${violation.nodes[0]?.html}`)).toEqual([]);
  },
);
