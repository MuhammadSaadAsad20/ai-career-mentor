import { useMutation } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { ApiError } from "../api";
import { Room } from "../room/Room";
import { RoomWindow, useDocumentTitle } from "./Layout";
import { Button, ErrorNotice } from "./ui";

/** One narrow column next to a view into the room. */
export function AuthPage({ title, children }: { title: string; children: ReactNode }) {
  useDocumentTitle(title);
  return (
    <div className="wrap grid gap-x-16 gap-y-8 py-4 sm:py-6 lg:min-h-[calc(100dvh-9.5rem)] lg:grid-cols-2">
      <RoomWindow className="h-40 sm:h-56 lg:h-auto lg:min-h-[34rem]">
        <Room view="seat" />
      </RoomWindow>
      <div className="arrive w-full max-w-md self-center justify-self-center pb-10 lg:py-10">
        <h1 className="wide text-4xl">{title}</h1>
        {children}
      </div>
    </div>
  );
}

/** A page with one form. `fields` receives the server's messages by field name. */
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
  const { mutate, isPending, error } = useMutation({ mutationFn: submit });
  const errors = error instanceof ApiError ? error.fields : {};
  return (
    <AuthPage title={title}>
      {intro ? <div className="mt-4 text-soft">{intro}</div> : null}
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
    </AuthPage>
  );
}
