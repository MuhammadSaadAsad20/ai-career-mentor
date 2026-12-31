import { type QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { type RouteObject, isRouteErrorResponse, useRouteError } from "react-router";
import type { ReactNode } from "react";
import { Layout, RequireAccount } from "./components/Layout";
import { Button } from "./components/ui";
import { History } from "./pages/History";
import { InterviewPage } from "./pages/InterviewPage";
import { Landing } from "./pages/Landing";
import { NewInterview } from "./pages/NewInterview";
import { NotFound } from "./pages/NotFound";
import { Privacy } from "./pages/Privacy";
import { Sample } from "./pages/Sample";
import { Settings } from "./pages/Settings";
import { Confirm, ForgotPassword, LogIn, ResetPassword, SignUp } from "./pages/auth";

/** Shown instead of a blank page if our own code fails. */
function Crash() {
  const error = useRouteError();
  if (!isRouteErrorResponse(error)) console.error(error);
  return (
    <div className="mx-auto grid max-w-md justify-items-start gap-4 px-4 pt-20">
      <h1 className="wide text-3xl">This page stopped working</h1>
      <p>Your submitted answers are safe. Reload the page to continue.</p>
      <Button onClick={() => location.reload()}>Reload page</Button>
    </div>
  );
}

export const routes: RouteObject[] = [
  {
    element: <Layout />,
    errorElement: <Crash />,
    children: [
      { path: "/", element: <Landing /> },
      { path: "/sample", element: <Sample /> },
      { path: "/privacy", element: <Privacy /> },
      { path: "/signup", element: <SignUp /> },
      { path: "/confirm", element: <Confirm /> },
      { path: "/login", element: <LogIn /> },
      { path: "/forgot-password", element: <ForgotPassword /> },
      { path: "/reset-password", element: <ResetPassword /> },
      {
        element: <RequireAccount />,
        children: [
          { path: "/interviews", element: <History /> },
          { path: "/interviews/new", element: <NewInterview /> },
          { path: "/interviews/:id", element: <InterviewPage /> },
          { path: "/settings", element: <Settings /> },
        ],
      },
      { path: "*", element: <NotFound /> },
    ],
  },
];

export function Providers({ client, children }: { client: QueryClient; children: ReactNode }) {
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}
