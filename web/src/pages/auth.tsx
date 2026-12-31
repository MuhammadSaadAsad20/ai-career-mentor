import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from "react-router";
import { api } from "../api";
import { AuthForm } from "../components/AuthForm";
import { useDocumentTitle } from "../components/Layout";
import { Button, ErrorNotice, Field } from "../components/ui";
import { useAccount, useSetAccount } from "../queries";

const EMAIL = { label: "Email address", name: "email", type: "email", autoComplete: "email", spellCheck: false };
const NEW_PASSWORD = { name: "password", type: "password", autoComplete: "new-password", minLength: 12, maxLength: 128 };
const PASSWORD_HINT = "At least 12 characters. A few unrelated words work well.";

export function SignUp() {
  const [email, setEmail] = useState<string | null>(null);
  const { data: account } = useAccount();
  if (account) return <Navigate to="/interviews" replace />;
  if (email !== null) return <CheckEmail email={email} />;
  return (
    <AuthForm
      title="Create an account"
      intro={
        <p>
          To write questions and feedback, we send your role and your answers to OpenAI. Leave out anything
          confidential, such as your employer’s code.
        </p>
      }
      action="Create account"
      submit={async ({ name = "", email = "", password = "" }) => {
        await api.signUp({ name, email, password });
        setEmail(email);
      }}
      fields={(errors) => (
        <>
          <Field label="Name" name="name" autoComplete="name" maxLength={100} error={errors.name} />
          <Field {...EMAIL} error={errors.email} />
          <Field label="Password" {...NEW_PASSWORD} hint={PASSWORD_HINT} error={errors.password} />
        </>
      )}
      after={
        <p>
          Already have an account?{" "}
          <Link to="/login" className="link">
            Log in
          </Link>
        </p>
      }
    />
  );
}

function CheckEmail({ email }: { email: string }) {
  useDocumentTitle("Check your email");
  return (
    <div className="mx-auto grid max-w-md gap-5 pt-10 sm:pt-16">
      <h1 className="font-voice text-3xl leading-tight sm:text-4xl">Check your email</h1>
      <p>
        We sent a message to <strong className="wrap-anywhere">{email}</strong>. Open the link in it to confirm your
        address. It works for 24 hours.
      </p>
      <Resend email={email} />
      <p>
        <Link to="/confirm" className="link">
          Enter the code yourself
        </Link>
      </p>
    </div>
  );
}

function Resend({ email }: { email: string }) {
  const { mutate, isPending, isSuccess, error } = useMutation({ mutationFn: () => api.resendCode(email) });
  return (
    <div className="grid justify-items-start gap-3">
      <Button look="secondary" busy={isPending} onClick={() => mutate()}>
        Send another email
      </Button>
      <p role="status" className="text-soft empty:hidden">
        {isSuccess ? "Another email is on its way. Only its link works now." : ""}
      </p>
      <ErrorNotice error={error} />
    </div>
  );
}

/** The code from an emailed link, which carries it after a #. */
function useLinkCode(): string {
  const { hash } = useLocation();
  return new URLSearchParams(hash.slice(1)).get("code") ?? "";
}

function CodeField({ code, error }: { code: string; error?: string }) {
  // Nothing to type for somebody who opened the link.
  if (code) return <input type="hidden" name="token" value={code} />;
  return (
    <Field
      label="Code from the email"
      name="token"
      autoComplete="one-time-code"
      autoCapitalize="none"
      spellCheck={false}
      maxLength={200}
      error={error}
    />
  );
}

export function Confirm() {
  const code = useLinkCode();
  const [done, setDone] = useState(false);
  if (done) return <Navigate to="/login" replace state={{ message: "Your email address is confirmed. Log in to start." }} />;
  return (
    // A button rather than confirming at once, so that whoever only opens the link decides.
    <AuthForm
      key={code}
      title="Confirm your email address"
      intro={<p>If you did not sign up for AI Career Mentor, close this page.</p>}
      action="Confirm address"
      submit={async ({ token = "" }) => {
        await api.confirmEmail(token.trim());
        setDone(true);
      }}
      fields={(errors) => <CodeField code={code} error={errors.token} />}
      after={
        <p className="text-soft">
          Has the code expired?{" "}
          <Link to="/signup" className="link">
            Sign up again
          </Link>{" "}
          to get a new one.
        </p>
      }
    />
  );
}

/** Only addresses in this app, so that a link cannot send somebody to another site after login. */
export function safeNext(next: string | null): string {
  return next && /^\/(?![/\\])/.test(next) ? next : "/interviews";
}

export function LogIn() {
  const { data: account } = useAccount();
  const [search] = useSearchParams();
  const setAccount = useSetAccount();
  const message = (useLocation().state as { message?: string } | null)?.message;
  if (account) return <Navigate to={safeNext(search.get("next"))} replace />;
  return (
    <AuthForm
      title="Log in"
      intro={
        message ? (
          <p role="status" className="font-medium text-good">
            {message}
          </p>
        ) : null
      }
      action="Log in"
      submit={async ({ email = "", password = "" }) => setAccount(await api.logIn(email, password))}
      fields={(errors) => (
        <>
          <Field {...EMAIL} error={errors.email} />
          <Field label="Password" name="password" type="password" autoComplete="current-password" maxLength={128} error={errors.password} />
        </>
      )}
      after={
        <>
          <p>
            <Link to="/forgot-password" className="link">
              Forgot your password?
            </Link>
          </p>
          <p>
            New here?{" "}
            <Link to="/signup" className="link">
              Create an account
            </Link>
          </p>
        </>
      }
    />
  );
}

export function ForgotPassword() {
  const [sent, setSent] = useState(false);
  return (
    <AuthForm
      title="Reset your password"
      intro={
        <p role="status">
          {sent
            ? "If this address has an account, an email with a link is on its way. The link works for 1 hour."
            : "Enter your email address, and we will send you a link for choosing a new password."}
        </p>
      }
      action={sent ? "Send another email" : "Send link"}
      submit={async ({ email = "" }) => {
        await api.forgotPassword(email);
        setSent(true);
      }}
      fields={(errors) => <Field {...EMAIL} error={errors.email} />}
      after={
        <p>
          <Link to="/reset-password" className="link">
            Enter the code yourself
          </Link>
        </p>
      }
    />
  );
}

export function ResetPassword() {
  const code = useLinkCode();
  const setAccount = useSetAccount();
  const navigate = useNavigate();
  return (
    <AuthForm
      key={code}
      title="Choose a new password"
      intro={<p>This logs you out on every device.</p>}
      action="Change password"
      submit={async ({ token = "", password = "" }) => {
        await api.resetPassword(token.trim(), password);
        setAccount(null); // The server ended every session. The login page sends logged-in people away.
        navigate("/login", { replace: true, state: { message: "Your password is changed. Log in with the new one." } });
      }}
      fields={(errors) => (
        <>
          <CodeField code={code} error={errors.token} />
          <Field label="New password" {...NEW_PASSWORD} hint={PASSWORD_HINT} error={errors.password} />
        </>
      )}
      after={
        <p className="text-soft">
          Has the code expired?{" "}
          <Link to="/forgot-password" className="link">
            Get a new one
          </Link>
        </p>
      }
    />
  );
}
