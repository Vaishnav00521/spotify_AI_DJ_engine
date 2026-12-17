import { useEffect, useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router";

import { ApiError } from "../api/http";
import { buttonPrimary, Field } from "../components/Field";
import { PageSkeleton, safeDestination } from "../components/RequireAuth";
import { useAuth } from "../state/auth";

const MIN_PASSWORD = 10;
const MAX_PASSWORD_BYTES = 72;

type Errors = Record<string, string>;

function describe(error: unknown): { fields: Errors; general: string | null } {
  if (error instanceof ApiError) {
    if (Object.keys(error.fields).length > 0) return { fields: error.fields, general: null };
    if (error.code === "RATE_LIMITED") {
      const wait = error.retryAfter ? ` Try again in ${error.retryAfter} seconds.` : "";
      return { fields: {}, general: `Too many attempts.${wait}` };
    }
    if (error.code === "EMAIL_TAKEN") {
      return { fields: { email: "An account with that email already exists." }, general: null };
    }
    return { fields: {}, general: error.message };
  }
  return { fields: {}, general: "Something went wrong. Try again." };
}

function AuthShell(props: { title: string; children: React.ReactNode; footer: React.ReactNode }) {
  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-6 px-5 py-12">
      <header>
        <p className="font-display text-sm text-violet">AI DJ Studio</p>
        <h1 className="mt-2 font-display text-3xl font-semibold tracking-tight">{props.title}</h1>
      </header>
      {props.children}
      <p className="text-sm text-muted">{props.footer}</p>
    </main>
  );
}

function useRedirectWhenSignedIn() {
  const status = useAuth((s) => s.status);
  const bootstrap = useAuth((s) => s.bootstrap);
  const location = useLocation();
  useEffect(() => {
    if (status === "unknown") void bootstrap();
  }, [status, bootstrap]);
  const from = safeDestination((location.state as { from?: unknown } | null)?.from);
  return { status, from };
}

export function LoginPage() {
  const { status, from } = useRedirectWhenSignedIn();
  const signIn = useAuth((s) => s.signIn);
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<Errors>({});
  const [general, setGeneral] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (status === "unknown") return <PageSkeleton />;
  if (status === "authenticated") return <Navigate to={from} replace />;

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    const next: Errors = {};
    if (!email.includes("@")) next.email = "Enter your email address.";
    if (!password) next.password = "Enter your password.";
    setErrors(next);
    setGeneral(null);
    if (Object.keys(next).length > 0) return;

    setBusy(true);
    try {
      await signIn(email.trim(), password);
      navigate(from, { replace: true });
    } catch (error) {
      const { fields, general: message } = describe(error);
      setErrors(fields);
      setGeneral(message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Sign in"
      footer={
        <>
          New here?{" "}
          <Link to="/register" state={{ from }} className="text-violet underline">
            Create an account
          </Link>
        </>
      }
    >
      <form onSubmit={onSubmit} noValidate className="space-y-4">
        <Field
          label="Email"
          type="email"
          autoComplete="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          error={errors.email}
        />
        <Field
          label="Password"
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          error={errors.password}
        />
        {general && (
          <p role="alert" className="text-sm text-coral">
            {general}
          </p>
        )}
        <button type="submit" disabled={busy} className={`${buttonPrimary} w-full`}>
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </AuthShell>
  );
}

export function RegisterPage() {
  const { status, from } = useRedirectWhenSignedIn();
  const signUp = useAuth((s) => s.signUp);
  const navigate = useNavigate();
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<Errors>({});
  const [general, setGeneral] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (status === "unknown") return <PageSkeleton />;
  if (status === "authenticated") return <Navigate to={from} replace />;

  function validate(): Errors {
    const next: Errors = {};
    const name = displayName.trim();
    if (name.length < 1 || name.length > 40) next.displayName = "Use 1 to 40 characters.";
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim())) next.email = "Enter a valid email address.";
    if (password.length < MIN_PASSWORD) {
      next.password = `Use at least ${MIN_PASSWORD} characters.`;
    } else if (new TextEncoder().encode(password).length > MAX_PASSWORD_BYTES) {
      next.password = `Use at most ${MAX_PASSWORD_BYTES} bytes.`;
    }
    return next;
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    const next = validate();
    setErrors(next);
    setGeneral(null);
    if (Object.keys(next).length > 0) return;

    setBusy(true);
    try {
      await signUp(email.trim(), password, displayName.trim());
      navigate(from, { replace: true });
    } catch (error) {
      const { fields, general: message } = describe(error);
      setErrors(fields);
      setGeneral(message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Create your account"
      footer={
        <>
          Already have one?{" "}
          <Link to="/login" state={{ from }} className="text-violet underline">
            Sign in
          </Link>
        </>
      }
    >
      <form onSubmit={onSubmit} noValidate className="space-y-4">
        <Field
          label="Display name"
          autoComplete="nickname"
          maxLength={80}
          value={displayName}
          onChange={(e) => setDisplayName(e.target.value)}
          error={errors.displayName}
        />
        <Field
          label="Email"
          type="email"
          autoComplete="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          error={errors.email}
        />
        <Field
          label="Password"
          type="password"
          autoComplete="new-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          error={errors.password}
          hint={`At least ${MIN_PASSWORD} characters.`}
        />
        {general && (
          <p role="alert" className="text-sm text-coral">
            {general}
          </p>
        )}
        <button type="submit" disabled={busy} className={`${buttonPrimary} w-full`}>
          {busy ? "Creating account…" : "Create account"}
        </button>
      </form>
    </AuthShell>
  );
}
