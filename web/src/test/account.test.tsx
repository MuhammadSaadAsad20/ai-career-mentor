import { screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { safeNext } from "../pages/auth";
import { ACCOUNT, LOGGED_OUT, failure, held, interview, openApp } from "./server";

const EMPTY = { body: { items: [], total: 0, limit: 20, offset: 0 } };

test("signing up says that answers go to OpenAI, then asks to check the email", async () => {
  const { user, sent } = openApp("/signup", {
    "GET /account": LOGGED_OUT,
    "POST /auth/signup": { status: 202, body: { message: "Check your email." } },
  });
  expect(await screen.findByText(/your answers to OpenAI/)).toBeVisible();
  await user.type(screen.getByLabelText("Name"), "Sam");
  await user.type(screen.getByLabelText("Email address"), "sam@example.com");
  await user.type(screen.getByLabelText("Password"), "four plain test words");
  await user.click(screen.getByRole("button", { name: "Create account" }));

  expect(await screen.findByRole("heading", { name: "Check your email" })).toBeVisible();
  expect(sent("POST /auth/signup")[0]?.body).toEqual({
    name: "Sam",
    email: "sam@example.com",
    password: "four plain test words",
  });
});

test("a message about one field appears at that field", async () => {
  const { user } = openApp("/signup", {
    "GET /account": LOGGED_OUT,
    "POST /auth/signup": failure(422, "invalid_request", "The request is not valid.", {
      details: [{ field: ["body", "password"], message: "This password is too common" }],
    }),
  });
  await user.type(await screen.findByLabelText("Name"), "Sam");
  await user.type(screen.getByLabelText("Email address"), "sam@example.com");
  await user.type(screen.getByLabelText("Password"), "passwordpassword");
  await user.click(screen.getByRole("button", { name: "Create account" }));

  await screen.findByText("This password is too common.");
  expect(screen.getByLabelText("Password")).toBeInvalid();
  expect(screen.getByLabelText("Password")).toHaveAccessibleDescription(/too common/);
  expect(screen.getByLabelText("Name")).toBeValid();
});

test("opening the emailed link does nothing until the button is pressed", async () => {
  const { user, sent } = openApp("/confirm#code=secret-code", {
    "GET /account": LOGGED_OUT,
    "POST /auth/verify-email": { body: { message: "Confirmed." } },
  });
  const button = await screen.findByRole("button", { name: "Confirm address" });
  expect(sent("POST /auth/verify-email")).toHaveLength(0);
  await user.click(button);
  expect(await screen.findByText("Your email address is confirmed. Log in to start.")).toBeVisible();
  expect(sent("POST /auth/verify-email")[0]?.body).toEqual({ token: "secret-code" });
});

test("a private page asks for a login first and then opens", async () => {
  const { user, address } = openApp("/interviews/1", {
    "GET /account": LOGGED_OUT,
    "POST /auth/login": { body: ACCOUNT },
    "GET /interviews/1": { body: interview() },
  });
  await user.type(await screen.findByLabelText("Email address"), "sam@example.com");
  await user.type(screen.getByLabelText("Password"), "four plain test words");
  await user.click(screen.getByRole("button", { name: "Log in" }));
  expect(await screen.findByText("Question text 1?")).toBeVisible();
  expect(address()).toBe("/interviews/1");
});

test("login never leads to another site", () => {
  expect(safeNext("/interviews/3?question=2")).toBe("/interviews/3?question=2");
  for (const next of [null, "", "https://evil.example", "//evil.example", "/\\evil.example", "javascript:alert(1)"]) {
    expect(safeNext(next)).toBe("/interviews");
  }
});

test("a new password logs out this page too, and says so", async () => {
  const { user, address, sent } = openApp("/reset-password#code=secret-code", {
    "POST /auth/reset-password": { body: { message: "Changed." } },
  });
  await screen.findByRole("link", { name: "Settings" }); // Logged in when opening the link.
  await user.type(screen.getByLabelText("New password"), "five other plain words");
  await user.click(screen.getByRole("button", { name: "Change password" }));
  expect(await screen.findByText("Your password is changed. Log in with the new one.")).toBeVisible();
  expect(address()).toBe("/login");
  expect(screen.queryByRole("link", { name: "Settings" })).not.toBeInTheDocument();
  expect(sent("POST /auth/reset-password")[0]?.body).toEqual({ token: "secret-code", password: "five other plain words" });
});

test("the next person to log in never sees the last person's interviews", async () => {
  const LIST = "GET /interviews?limit=20&offset=0";
  const { user, handlers } = openApp("/interviews", {
    [LIST]: { body: { items: [interview({ role: "First person's role" })], total: 1, limit: 20, offset: 0 } },
    "GET /interviews/1": LOGGED_OUT,
    "POST /auth/login": { body: { ...ACCOUNT, name: "Kim" } },
  });
  await user.click(await screen.findByRole("link", { name: "First person's role" })); // The session has ended.
  await user.type(await screen.findByLabelText("Email address"), "kim@example.com");
  await user.type(screen.getByLabelText("Password"), "four plain test words");
  const list = held<{ body: unknown }>();
  handlers[LIST] = () => list.promise;
  handlers["GET /interviews/1"] = failure(404, "not_found", "Interview not found.");
  await user.click(screen.getByRole("button", { name: "Log in" }));
  await user.click(await screen.findByRole("link", { name: "Interviews" }));
  expect(await screen.findByRole("heading", { name: "Your interviews" })).toBeVisible();
  expect(screen.queryByText("First person's role")).not.toBeInTheDocument();
  list.release(EMPTY);
  expect(await screen.findByText("No interviews yet")).toBeVisible();
});

test("logging out clears drafts, which are private", async () => {
  localStorage.setItem("draft:101", "Half an answer");
  const { user, sent, address } = openApp("/interviews", {
    "GET /interviews?limit=20&offset=0": EMPTY,
    "POST /auth/logout": { status: 204 },
  });
  await user.click(await screen.findByRole("button", { name: "Log out" }));
  expect(await screen.findByRole("link", { name: "Log in" })).toBeVisible();
  expect(sent("POST /auth/logout")[0]?.csrf).toBe("csrf-1");
  expect(address()).toBe("/");
  expect(localStorage.getItem("draft:101")).toBeNull();
});

test("a session that ended elsewhere leads to the login page", async () => {
  const { address } = openApp("/interviews", { "GET /interviews?limit=20&offset=0": LOGGED_OUT });
  await waitFor(() => expect(address()).toBe("/login?next=%2Finterviews"));
});

test("deleting the account needs the password and shows why it failed", async () => {
  const { user, sent, handlers, address } = openApp("/settings", {
    "DELETE /account": failure(403, "wrong_password", "The password is wrong."),
  });
  await user.click(await screen.findByRole("button", { name: "Delete account" }));
  const dialog = within(screen.getByRole("dialog"));
  await user.type(dialog.getByLabelText("Your password"), "not this one");
  await user.click(dialog.getByRole("button", { name: "Delete account" }));
  expect(await dialog.findByRole("alert")).toHaveTextContent("The password is wrong.");

  handlers["DELETE /account"] = { status: 204 };
  await user.click(dialog.getByRole("button", { name: "Delete account" }));
  await waitFor(() => expect(address()).toBe("/"));
  expect(sent("DELETE /account")[0]?.body).toEqual({ password: "not this one" });
  expect(await screen.findByRole("link", { name: "Log in" })).toBeVisible();
});

test("a chosen theme is applied and remembered", async () => {
  const { user } = openApp("/settings");
  await user.click(await screen.findByRole("radio", { name: "Dark" }));
  expect(document.documentElement.dataset.theme).toBe("dark");
  expect(localStorage.getItem("theme")).toBe("dark");
});
