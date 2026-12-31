import { useMutation } from "@tanstack/react-query";
import { type ReactNode, useEffect, useRef } from "react";
import { Link, NavLink, Navigate, Outlet, ScrollRestoration, useLocation, useNavigate } from "react-router";
import { api } from "../api";
import { useAccount, useForgetAccount } from "../queries";
import { Rings } from "../room/Room";
import { ButtonLink, ErrorNotice, LoadError, Loading } from "./ui";

const TAB =
  "inline-flex min-h-11 items-center rounded-full px-3 font-medium whitespace-nowrap transition-colors duration-200 hover:bg-ink/8 " +
  "aria-[current=page]:bg-ink/10 aria-[current=page]:font-semibold sm:px-4";

function Header({ overRoom }: { overRoom: boolean }) {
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
    <header
      data-theme={overRoom ? "dark" : undefined}
      className={overRoom ? "absolute inset-x-0 top-0 z-20 text-ink" : "border-b border-line"}
    >
      <nav aria-label="Main" className="wrap flex items-center gap-x-1 py-3 sm:gap-x-2">
        <Link to="/" className="flex min-h-11 items-center gap-3 font-semibold" translate="no">
          <Rings className="h-7 w-auto" />
          <span className={account ? "max-md:sr-only" : "max-[22rem]:sr-only"}>AI Career Mentor</span>
        </Link>
        <span className="flex-1" />
        {account ? (
          <>
            <NavLink to="/interviews" className={TAB} viewTransition>
              Interviews
            </NavLink>
            <NavLink to="/settings" className={TAB} viewTransition>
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
      <div className="wrap empty:hidden">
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
  const front = pathname === "/";
  return (
    <div className="flex min-h-dvh flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-30 focus:bg-surface focus:p-3">
        Skip to content
      </a>
      <Header overRoom={front} />
      <main id="main" ref={main} tabIndex={-1} className="flex-1">
        <Outlet />
      </main>
      <footer data-theme={front ? "dark" : undefined} className="border-t border-line bg-page text-soft">
        <div className="wrap flex flex-wrap items-center justify-between gap-x-8 gap-y-1 py-4 text-sm">
          <p>Feedback is written by AI and can be wrong. Use it to practise, not to judge your ability.</p>
          <Link to="/privacy" className="link inline-flex min-h-11 items-center">
            Privacy
          </Link>
        </div>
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
    <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-4 pt-10 pb-8">
      <h1 className="wide text-4xl wrap-anywhere sm:text-5xl">{title}</h1>
      {children}
    </div>
  );
}

/** A view into the room, with light text over it in every theme. */
export function RoomWindow({ className = "", children }: { className?: string; children: ReactNode }) {
  return (
    <div data-theme="dark" className={`relative isolate overflow-hidden rounded-window bg-page text-ink ${className}`}>
      {children}
    </div>
  );
}

export function useDocumentTitle(title: string): void {
  useEffect(() => {
    document.title = title === "AI Career Mentor" ? title : `${title} · AI Career Mentor`;
  }, [title]);
}
