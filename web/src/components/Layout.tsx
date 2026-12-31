import { useMutation } from "@tanstack/react-query";
import { type ReactNode, useEffect, useRef } from "react";
import { Link, NavLink, Navigate, Outlet, ScrollRestoration, useLocation, useNavigate } from "react-router";
import { api } from "../api";
import { useAccount, useForgetAccount } from "../queries";
import { ButtonLink, ErrorNotice, LoadError, Loading } from "./ui";

const TAB =
  "inline-flex min-h-11 items-center px-1 whitespace-nowrap underline-offset-8 hover:underline aria-[current=page]:font-semibold " +
  "aria-[current=page]:underline aria-[current=page]:decoration-mark aria-[current=page]:decoration-4";

function Logo() {
  return (
    <Link to="/" className="flex min-h-11 items-center gap-2.5 font-voice text-lg leading-none" translate="no">
      <img src="/favicon.svg" alt="" width="30" height="30" />
      <span className="max-[26rem]:sr-only">AI Career Mentor</span>
    </Link>
  );
}

function Header() {
  const { data: account } = useAccount();
  const forget = useForgetAccount();
  const navigate = useNavigate();
  const logOut = useMutation({
    mutationFn: api.logOut,
    onSuccess: () => {
      navigate("/", { flushSync: true }); // First, or this page would send them to the login page.
      forget();
    },
  });
  return (
    <header className="border-b border-line">
      <nav aria-label="Main" className="mx-auto flex max-w-6xl items-center gap-x-4 px-4 py-2 sm:gap-x-7 sm:px-6">
        <Logo />
        <span className="flex-1" />
        {account ? (
          <>
            <NavLink to="/interviews" className={TAB}>
              Interviews
            </NavLink>
            <NavLink to="/settings" className={TAB}>
              Settings
            </NavLink>
            <button type="button" className={TAB} disabled={logOut.isPending} onClick={() => logOut.mutate()}>
              Log out
            </button>
          </>
        ) : account === null ? (
          <>
            <NavLink to="/login" className={TAB}>
              Log in
            </NavLink>
            <ButtonLink to="/signup" className="max-sm:px-4">
              Sign up
            </ButtonLink>
          </>
        ) : null}
      </nav>
      <div className="mx-auto max-w-6xl px-4 empty:hidden sm:px-6">
        <ErrorNotice error={logOut.error} />
      </div>
    </header>
  );
}

export function Layout() {
  const { pathname } = useLocation();
  const main = useRef<HTMLElement>(null);
  const first = useRef(true);
  useEffect(() => {
    // The browser does this after loading a page. We change pages without one.
    if (first.current) first.current = false;
    else main.current?.focus({ preventScroll: true });
  }, [pathname]);
  return (
    <div className="flex min-h-dvh flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-10 focus:bg-surface focus:p-3">
        Skip to content
      </a>
      <Header />
      <main id="main" ref={main} tabIndex={-1} className="mx-auto w-full max-w-6xl flex-1 px-4 pb-20 sm:px-6">
        <Outlet />
      </main>
      <footer className="border-t border-line">
        <p className="mx-auto max-w-6xl px-4 py-6 text-sm text-soft sm:px-6">
          Feedback is written by AI and can be wrong. Use it to practise, not to judge your ability.
        </p>
      </footer>
      <ScrollRestoration />
    </div>
  );
}

/** Pages inside need a login. Others see the login page first and then come back. */
export function RequireAccount() {
  const { data: account, error, refetch } = useAccount();
  const { pathname, search } = useLocation();
  if (account) return <Outlet />;
  if (account === null) return <Navigate to={`/login?next=${encodeURIComponent(pathname + search)}`} replace />;
  return error ? <LoadError error={error} retry={refetch} /> : <Loading />;
}

export function PageTitle({ title, children }: { title: string; children?: ReactNode }) {
  useDocumentTitle(title);
  return (
    <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-4 pt-10 pb-8">
      <h1 className="font-voice text-3xl leading-tight sm:text-4xl">{title}</h1>
      {children}
    </div>
  );
}

export function useDocumentTitle(title: string): void {
  useEffect(() => {
    document.title = title === "AI Career Mentor" ? title : `${title} · AI Career Mentor`;
  }, [title]);
}
