import { type ComponentProps, type ReactNode, useEffect, useId, useRef } from "react";
import { Link, type LinkProps } from "react-router";
import { ApiError } from "../api";

const LOOKS = {
  primary: "bg-action text-on-action hover:bg-action-strong",
  secondary: "text-ink ring-1 ring-control ring-inset hover:bg-ink/8",
  danger: "text-bad ring-1 ring-bad ring-inset hover:bg-bad-soft",
};
const BUTTON =
  "inline-flex min-h-12 items-center justify-center gap-2.5 rounded-full px-6 py-2.5 text-center font-semibold " +
  "transition duration-200 ease-land active:scale-[0.97] disabled:opacity-55 disabled:active:scale-100";

type Look = keyof typeof LOOKS;

export function Button({
  look = "primary",
  busy = false,
  children,
  className = "",
  ...rest
}: ComponentProps<"button"> & { look?: Look; busy?: boolean }) {
  return (
    <button type="button" {...rest} disabled={busy || rest.disabled} className={`${BUTTON} ${LOOKS[look]} ${className}`}>
      {busy ? <Spinner /> : null}
      {children}
    </button>
  );
}

export function ButtonLink({ look = "primary", className = "", ...rest }: LinkProps & { look?: Look }) {
  return <Link {...rest} className={`${BUTTON} ${LOOKS[look]} ${className}`} />;
}

export function Spinner() {
  return (
    <span
      aria-hidden
      className="size-4 shrink-0 animate-spin rounded-full border-2 border-current border-r-transparent"
    />
  );
}

export const CONTROL =
  "w-full rounded-xl bg-surface px-4 py-3 text-ink ring-1 ring-control ring-inset placeholder:text-soft " +
  "transition-shadow duration-200 hover:ring-ink aria-invalid:ring-2 aria-invalid:ring-bad";

export function Field({
  label,
  hint,
  error,
  ...input
}: ComponentProps<"input"> & { label: string; hint?: ReactNode; error?: string }) {
  const id = useId();
  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block font-semibold">
        {label}
      </label>
      <input
        id={id}
        required
        aria-invalid={error ? true : undefined}
        aria-describedby={[hint ? `${id}-hint` : "", error ? `${id}-error` : ""].join(" ").trim() || undefined}
        {...input}
        className={CONTROL}
      />
      {hint ? (
        <p id={`${id}-hint`} className="mt-1.5 text-sm text-soft">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={`${id}-error`} className="mt-1.5 text-sm font-medium text-bad">
          {error}
        </p>
      ) : null}
    </div>
  );
}

/** One row of a panel, with its heading at the side. */
export function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="grid gap-x-10 gap-y-3 p-5 sm:grid-cols-[14rem_1fr] sm:p-8">
      <h2 className="text-lg font-semibold">{title}</h2>
      <div className="grid max-w-prose justify-items-start gap-4">{children}</div>
    </section>
  );
}

/** Announced by screen readers as soon as it appears. */
export function ErrorNotice({ error }: { error: Error | null }) {
  if (!error) return null;
  // Our own errors are written for people. Anything else would be a bug, so do not show its text.
  const message =
    error instanceof ApiError ? error.message : "Something went wrong on this page. Reload it, then try again.";
  return (
    <p role="alert" className="rounded-xl bg-bad-soft px-4 py-3 text-bad">
      {message}
    </p>
  );
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="wrap py-10">
      <p role="status" className="flex items-center gap-3 text-soft">
        <Spinner /> {label}
      </p>
      <div aria-hidden className="mt-8 grid animate-pulse gap-4">
        <div className="h-64 rounded-window bg-track" />
        <div className="h-16 rounded-panel bg-track" />
        <div className="h-16 rounded-panel bg-track" />
      </div>
    </div>
  );
}

export function LoadError({ error, retry }: { error: Error; retry: () => void }) {
  return (
    <div className="wrap grid justify-items-start gap-4 py-12">
      <ErrorNotice error={error} />
      <Button look="secondary" onClick={retry}>
        Try again
      </Button>
    </div>
  );
}

/** The browser's own dialog, which keeps the focus inside and closes with Escape. */
export function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-labelledby={id}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      className="m-auto w-[min(32rem,calc(100vw-2rem))] overscroll-contain rounded-window bg-surface p-7 text-ink"
    >
      <h2 id={id} className="wide mb-4 text-2xl">
        {title}
      </h2>
      {children}
    </dialog>
  );
}
