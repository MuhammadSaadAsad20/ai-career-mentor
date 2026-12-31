import { useMutation } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { ApiError } from "../api";
import { useDocumentTitle } from "./Layout";
import { Button, ErrorNotice } from "./ui";

/** A narrow page with one form. `fields` receives the server's messages by field name. */
export function AuthForm({
  title,
  intro,
  action,
  submit,
  fields,
  after,
}: {
  title: string;
  intro?: ReactNode;
  action: string;
  submit: (values: Record<string, string>) => Promise<unknown>;
  fields: (errors: Record<string, string>) => ReactNode;
  after?: ReactNode;
}) {
  useDocumentTitle(title);
  const { mutate, isPending, error } = useMutation({ mutationFn: submit });
  const errors = error instanceof ApiError ? error.fields : {};
  return (
    <div className="mx-auto max-w-md pt-10 sm:pt-16">
      <h1 className="font-voice text-3xl leading-tight sm:text-4xl">{title}</h1>
      {intro ? <div className="mt-3 text-soft">{intro}</div> : null}
      <form
        className="mt-7 grid gap-5"
        onSubmit={(event) => {
          event.preventDefault();
          mutate(Object.fromEntries(new FormData(event.currentTarget)) as Record<string, string>);
        }}
      >
        {fields(errors)}
        <ErrorNotice error={Object.keys(errors).length ? null : error} />
        <Button type="submit" busy={isPending}>
          {action}
        </Button>
      </form>
      {after ? <div className="mt-7 grid gap-3">{after}</div> : null}
    </div>
  );
}
