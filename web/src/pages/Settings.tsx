import { useMutation } from "@tanstack/react-query";
import { type ReactNode, useState } from "react";
import { useNavigate } from "react-router";
import { api } from "../api";
import { PageTitle } from "../components/Layout";
import { Button, Dialog, ErrorNotice, Field } from "../components/ui";
import { useAccount, useForgetAccount } from "../queries";
import { type Theme, readTheme, saveTheme } from "../theme";

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="grid gap-x-10 gap-y-3 p-5 sm:grid-cols-[14rem_1fr] sm:p-8">
      <h2 className="text-lg font-semibold">{title}</h2>
      <div className="grid max-w-prose justify-items-start gap-4">{children}</div>
    </section>
  );
}

export function Settings() {
  const { data: account } = useAccount();
  const [deleting, setDeleting] = useState(false);
  const [theme, setTheme] = useState(readTheme);
  const reset = useMutation({ mutationFn: api.forgotPassword });
  if (!account) return null;
  return (
    <div className="wrap max-w-5xl pb-20">
      <PageTitle title="Settings" />
      <div className="panel divide-y divide-line">
      <Section title="Account">
        <p>
          <span className="block font-semibold wrap-anywhere">{account.name}</span>
          <span className="text-soft wrap-anywhere">{account.email}</span>
        </p>
      </Section>
      <Section title="Appearance">
        <fieldset className="flex flex-wrap gap-x-6 gap-y-1">
          <legend className="sr-only">Appearance</legend>
          {(
            [
              ["system", "Same as this device"],
              ["light", "Light"],
              ["dark", "Dark"],
            ] satisfies [Theme, string][]
          ).map(([value, name]) => (
            <label key={value} className="flex min-h-11 cursor-pointer items-center gap-2">
              <input
                type="radio"
                name="theme"
                className="size-4 accent-action"
                checked={theme === value}
                onChange={() => {
                  setTheme(value);
                  saveTheme(value);
                }}
              />
              {name}
            </label>
          ))}
        </fieldset>
      </Section>
      <Section title="Password">
        <p>We email you a link for choosing a new password. Using it logs you out on every device.</p>
        <Button look="secondary" busy={reset.isPending} onClick={() => reset.mutate(account.email)}>
          Email me a link
        </Button>
        <p role="status" className="font-medium text-good empty:hidden">
          {reset.isSuccess ? "The link is on its way. It works for 1 hour." : ""}
        </p>
        <ErrorNotice error={reset.error} />
      </Section>
      <Section title="Delete account">
        <p>
          This deletes your account and all your interviews for good. We keep only what your interviews cost us, with
          nothing that connects it to you.
        </p>
        <Button look="danger" onClick={() => setDeleting(true)}>
          Delete account
        </Button>
      </Section>
      </div>
      {deleting ? <DeleteAccountDialog onClose={() => setDeleting(false)} /> : null}
    </div>
  );
}

function DeleteAccountDialog({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  const forget = useForgetAccount();
  const remove = useMutation({
    mutationFn: api.deleteAccount,
    onSuccess: () => {
      navigate("/", { flushSync: true });
      forget();
    },
  });
  return (
    <Dialog title="Delete your account?" onClose={onClose}>
      <form
        className="grid gap-5"
        onSubmit={(event) => {
          event.preventDefault();
          remove.mutate(String(new FormData(event.currentTarget).get("password")));
        }}
      >
        <p>All your interviews, answers and feedback will be gone. You cannot undo this.</p>
        <Field label="Your password" name="password" type="password" autoComplete="current-password" maxLength={128} />
        <ErrorNotice error={remove.error} />
        <div className="flex flex-wrap justify-end gap-3">
          <Button look="secondary" onClick={onClose}>
            Keep my account
          </Button>
          <Button type="submit" look="danger" busy={remove.isPending}>
            Delete account
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
