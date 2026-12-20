import { AnimatePresence, m, useAnimationControls } from "motion/react";
import { PhotoBanner } from "../components/PhotoBanner";
import { createContext, useContext, useEffect, useRef, useState, type ComponentProps, type FormEvent, type ReactNode } from "react";
import { Link, Navigate, useLocation, useNavigate, useOutlet } from "react-router";

import { redeemPasswordReset } from "../api/endpoints";
import { ApiError } from "../api/http";
import { BackButton } from "../components/BackButton";
import { buttonPrimary, Field } from "../components/Field";
import { safeDestination } from "../components/RequireAuth";
import { LogoMark } from "../motion/LogoMark";
import { useMotionLevel } from "../motion/level";
import { Pressable } from "../motion/Pressable";
import { Skeleton } from "../motion/Skeleton";
import { emit, onSignal, setCalm } from "../motion/signals";
import { dur, ease, spring } from "../motion/tokens";
import { useAuth } from "../state/auth";
import { CooldownRing, useCooldown } from "./auth/CooldownRing";
import { markEntered, shouldPlayEntrance } from "./auth/entrance";
import { LivePreview } from "./auth/LivePreview";
import { MAX_PASSWORD_BYTES, MIN_PASSWORD } from "./auth/strength";
import { StrengthBar } from "./auth/StrengthBar";

type Errors = Record<string, string>;

interface Described {
  fields: Errors;
  general: string | null;
  retryAfter: number;
}

function describe(error: unknown): Described {
  if (error instanceof ApiError) {
    if (Object.keys(error.fields).length > 0) return { fields: error.fields, general: null, retryAfter: 0 };
    if (error.code === "RATE_LIMITED") {
      const wait = error.retryAfter ? ` Try again in ${error.retryAfter} seconds.` : "";
      return { fields: {}, general: `Too many attempts.${wait}`, retryAfter: error.retryAfter ?? 0 };
    }
    if (error.code === "EMAIL_TAKEN") {
      return { fields: { email: "An account with that email already exists." }, general: null, retryAfter: 0 };
    }
    return { fields: {}, general: error.message, retryAfter: 0 };
  }
  return { fields: {}, general: "Something went wrong. Try again.", retryAfter: 0 };
}

const EntranceContext = createContext(false);

function Rise({ index, children }: { index: number; children: ReactNode }) {
  const entrance = useContext(EntranceContext);
  if (!entrance) return <div>{children}</div>;
  return (
    <div className="rise-in" style={{ animationDelay: `${0.35 + index * 0.04}s` }}>
      {children}
    </div>
  );
}

function AuthHeading({ title, eyebrow }: { title: string; eyebrow: string }) {
  const entrance = useContext(EntranceContext);
  return (
    <header className="space-y-1">
      <p className="text-sm text-muted">{eyebrow}</p>
      <h1 aria-label={title} className="font-display text-3xl font-semibold tracking-tight">
        {entrance
          ? Array.from(title).map((char, i) => (
              <span
                key={i}
                aria-hidden="true"
                className="rise-in inline-block whitespace-pre"
                style={{ animationDelay: `${0.2 + i * 0.018}s` }}
              >
                {char}
              </span>
            ))
          : title}
      </h1>
    </header>
  );
}

function AuthSkeleton() {
  return (
    <div role="status" aria-label="Loading" className="space-y-4">
      <Skeleton className="h-9 w-40 rounded" />
      <Skeleton className="h-14 rounded-(--radius-control)" />
      <Skeleton className="h-14 rounded-(--radius-control)" />
      <Skeleton className="h-11 rounded-(--radius-control)" />
    </div>
  );
}

export function AuthLayout() {
  const outlet = useOutlet();
  const { pathname } = useLocation();
  const level = useMotionLevel();
  const [entrance] = useState(() => level === "full" && shouldPlayEntrance());
  const [bounce, setBounce] = useState(0);
  const [flash, setFlash] = useState(false);
  const controls = useAnimationControls();
  const lastBounce = useRef(0);

  useEffect(() => {
    markEntered();
    return () => setCalm(false);
  }, []);

  useEffect(
    () =>
      onSignal((signal) => {
        const now = Date.now();
        if (signal === "keystroke" || signal === "success") {
          if (signal === "success" || now - lastBounce.current > 180) {
            lastBounce.current = now;
            setBounce((n) => n + 1);
          }
        } else if (signal === "error") {
          if (level === "full") void controls.start({ x: [0, -8, 8, -6, 6, -3, 0], transition: { duration: 0.32 } });
          setFlash(true);
          setTimeout(() => setFlash(false), 600);
        }
      }),
    [controls, level],
  );

  const content = <EntranceContext.Provider value={entrance}>{outlet}</EntranceContext.Provider>;

  return (
    <main className="relative mx-auto grid min-h-screen max-w-7xl items-center gap-8 px-5 py-6 lg:grid-cols-[1.35fr_1fr] lg:gap-14 lg:px-10">
      <PhotoBanner as="section" name="login" label="About AI DJ Studio" className="space-y-5 p-6 lg:space-y-4 lg:p-8">
        <div className="flex items-center gap-3">
          <LogoMark size={44} entrance={entrance} bounceKey={bounce} />
          <span className="font-display text-lg text-violet">AI DJ Studio</span>
        </div>
        <p className="max-w-xl font-display text-2xl leading-tight sm:text-3xl lg:text-4xl xl:text-[2.6rem]">
          Vote the queue. Feel the room.{" "}
          <span className="bg-gradient-to-r from-violet to-cyan bg-clip-text text-transparent">Let the AI DJ keep it in key.</span>
        </p>
        <p className="max-w-md text-muted [@media(max-height:760px)]:hidden">
          A shared listening room where everyone steers the music and an AI DJ explains every pick.
        </p>
        <LivePreview className="hidden max-w-xl lg:block [@media(max-height:740px)]:!hidden" />
      </PhotoBanner>
      <m.div animate={controls} className="w-full max-w-md justify-self-center lg:justify-self-end">
        <BackButton className="mb-2 -ml-3" />
        <div className={`glass-card rounded-(--radius-panel) p-6 transition-colors duration-200 sm:p-8 ${flash ? "!border-coral" : ""}`}>
          {level === "off" ? (
            <div key={pathname}>{content}</div>
          ) : (
            <m.div layout transition={spring.soft}>
              <AnimatePresence mode="wait" initial={false}>
                <m.div
                  key={pathname}
                  initial={{ opacity: 0, y: level === "full" ? 8 : 0 }}
                  animate={{ opacity: 1, y: 0, transition: { duration: dur.panel, ease: ease.out } }}
                  exit={{ opacity: 0, transition: { duration: dur.control } }}
                >
                  {content}
                </m.div>
              </AnimatePresence>
            </m.div>
          )}
        </div>
      </m.div>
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

function EyeIcon({ shown }: { shown: boolean }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z" />
      <circle cx="12" cy="12" r="3" />
      {!shown && <path d="M4 4l16 16" />}
    </svg>
  );
}

function PasswordField({ label = "Password", ...props }: Omit<ComponentProps<typeof Field>, "type" | "label" | "floating" | "trailing"> & { label?: string }) {
  const [shown, setShown] = useState(false);
  return (
    <Field
      {...props}
      label={label}
      floating
      type={shown ? "text" : "password"}
      onFocus={(event) => {
        setCalm(true);
        props.onFocus?.(event);
      }}
      onBlur={(event) => {
        setCalm(false);
        props.onBlur?.(event);
      }}
      trailing={
        <button
          type="button"
          aria-pressed={shown}
          aria-label={shown ? "Hide password" : "Show password"}
          onClick={() => setShown((v) => !v)}
          className="grid h-11 w-11 place-items-center rounded text-muted transition-colors hover:text-text"
        >
          <EyeIcon shown={shown} />
        </button>
      }
    />
  );
}

function SubmitButton({ busy, busyText, label, cooldown }: { busy: boolean; busyText: string; label: string; cooldown: { seconds: number; total: number } }) {
  return (
    <Pressable type="submit" loading={busy} loadingText={busyText} disabled={cooldown.seconds > 0} className="w-full">
      <span className="inline-flex items-center justify-center gap-3">
        {label}
        {cooldown.seconds > 0 && <CooldownRing seconds={cooldown.seconds} total={cooldown.total} />}
      </span>
    </Pressable>
  );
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
  const cooldown = useCooldown();

  if (status === "unknown") return <AuthSkeleton />;
  if (status === "authenticated") return <Navigate to={from} replace />;

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    const next: Errors = {};
    if (!email.includes("@")) next.email = "Enter your email address.";
    if (!password) next.password = "Enter your password.";
    setErrors(next);
    setGeneral(null);
    if (Object.keys(next).length > 0) {
      emit("error");
      return;
    }

    setBusy(true);
    try {
      await signIn(email.trim(), password);
      emit("success");
      navigate(from, { replace: true });
    } catch (error) {
      const { fields, general: message, retryAfter } = describe(error);
      setErrors(fields);
      setGeneral(message);
      if (retryAfter > 0) cooldown.start(retryAfter);
      emit("error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <AuthHeading title="Sign in" eyebrow="Welcome back" />
      <form onSubmit={onSubmit} noValidate className="space-y-4">
        <Rise index={0}>
          <Field
            label="Email"
            floating
            type="email"
            autoComplete="email"
            value={email}
            onChange={(e) => {
              setEmail(e.target.value);
              emit("keystroke");
            }}
            error={errors.email}
          />
        </Rise>
        <Rise index={1}>
          <PasswordField
            autoComplete="current-password"
            value={password}
            onChange={(e) => {
              setPassword(e.target.value);
              emit("keystroke");
            }}
            error={errors.password}
          />
        </Rise>
        {general && (
          <p role="alert" className="text-sm text-coral">
            {general}
          </p>
        )}
        <Rise index={2}>
          <SubmitButton busy={busy} busyText="Signing in" label="Sign in" cooldown={cooldown} />
        </Rise>
      </form>
      <Rise index={3}>
        <p className="text-sm text-muted">
          <Link to="/forgot-password" className="text-violet underline">
            Forgot your password?
          </Link>
        </p>
        <p className="mt-2 text-sm text-muted">
          New here?{" "}
          <Link to="/register" state={{ from }} className="text-violet underline">
            Create an account
          </Link>
        </p>
      </Rise>
    </div>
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
  const cooldown = useCooldown();

  if (status === "unknown") return <AuthSkeleton />;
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
    if (Object.keys(next).length > 0) {
      emit("error");
      return;
    }

    setBusy(true);
    try {
      await signUp(email.trim(), password, displayName.trim());
      emit("success");
      navigate(from, { replace: true });
    } catch (error) {
      const { fields, general: message, retryAfter } = describe(error);
      setErrors(fields);
      setGeneral(message);
      if (retryAfter > 0) cooldown.start(retryAfter);
      emit("error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <AuthHeading title="Create your account" eyebrow="Join the room" />
      <form onSubmit={onSubmit} noValidate className="space-y-4">
        <Rise index={0}>
          <Field
            label="Display name"
            floating
            autoComplete="nickname"
            maxLength={80}
            value={displayName}
            onChange={(e) => {
              setDisplayName(e.target.value);
              emit("keystroke");
            }}
            error={errors.displayName}
          />
        </Rise>
        <Rise index={1}>
          <Field
            label="Email"
            floating
            type="email"
            autoComplete="email"
            value={email}
            onChange={(e) => {
              setEmail(e.target.value);
              emit("keystroke");
            }}
            error={errors.email}
          />
        </Rise>
        <Rise index={2}>
          <PasswordField
            autoComplete="new-password"
            value={password}
            onChange={(e) => {
              setPassword(e.target.value);
              emit("keystroke");
            }}
            error={errors.password}
            hint={`At least ${MIN_PASSWORD} characters.`}
          />
          <div className="mt-2">
            <StrengthBar password={password} />
          </div>
        </Rise>
        {general && (
          <p role="alert" className="text-sm text-coral">
            {general}
          </p>
        )}
        <Rise index={3}>
          <SubmitButton busy={busy} busyText="Creating account" label="Create account" cooldown={cooldown} />
        </Rise>
      </form>
      <Rise index={4}>
        <p className="text-sm text-muted">
          Already have one?{" "}
          <Link to="/login" state={{ from }} className="text-violet underline">
            Sign in
          </Link>
        </p>
      </Rise>
    </div>
  );
}

export function ForgotPasswordPage() {
  return (
    <div className="space-y-6">
      <AuthHeading title="Locked out?" eyebrow="Forgot your password" />
      <Rise index={0}>
        <p className="text-sm text-muted">
          AI DJ Studio does not send email. Ask an admin of your studio to create a one-time reset link for your
          account. They send it to you, you open it, and you choose a new password.
        </p>
      </Rise>
      <Rise index={1}>
        <p className="text-sm text-muted">
          The link works once and expires after an hour. Opening it signs you out everywhere.
        </p>
      </Rise>
      <Rise index={2}>
        <p className="text-sm text-muted">
          Running the server yourself and locked out of the admin account? Run{" "}
          <code className="rounded bg-raised px-1">python -m scripts.reset_password --email you@example.com</code> on the
          server to print a link.
        </p>
      </Rise>
      <Rise index={3}>
        <Link to="/login" className="text-sm text-violet underline">
          Back to sign in
        </Link>
      </Rise>
    </div>
  );
}

function tokenFromHash(hash: string): string {
  return new URLSearchParams(hash.startsWith("#") ? hash.slice(1) : hash).get("token") ?? "";
}

export function ResetPasswordPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const [token] = useState(() => tokenFromHash(location.hash));
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [errors, setErrors] = useState<Errors>({});
  const [general, setGeneral] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const cooldown = useCooldown();

  useEffect(() => {
    if (location.hash) navigate({ pathname: location.pathname, search: location.search }, { replace: true });
  }, [location.hash, location.pathname, location.search, navigate]);

  if (done) {
    return (
      <div className="space-y-6">
        <AuthHeading title="Password changed" eyebrow="All set" />
        <Rise index={0}>
          <p role="status" className="text-sm text-muted">
            You were signed out everywhere. Sign in with your new password.
          </p>
        </Rise>
        <Rise index={1}>
          <Link to="/login" className={`${buttonPrimary} inline-flex w-full items-center justify-center`}>
            Sign in
          </Link>
        </Rise>
      </div>
    );
  }

  if (!token) {
    return (
      <div className="space-y-6">
        <AuthHeading title="Reset link needed" eyebrow="Choose a new password" />
        <p role="alert" className="text-sm text-coral">
          This page needs the link an admin made for you. Open the whole link, or ask for a new one.
        </p>
        <Link to="/forgot-password" className="text-sm text-violet underline">
          How to get a link
        </Link>
      </div>
    );
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    const next: Errors = {};
    if (password.length < MIN_PASSWORD) {
      next.password = `Use at least ${MIN_PASSWORD} characters.`;
    } else if (new TextEncoder().encode(password).length > MAX_PASSWORD_BYTES) {
      next.password = `Use at most ${MAX_PASSWORD_BYTES} bytes.`;
    }
    if (confirm !== password) next.confirm = "The two passwords differ.";
    setErrors(next);
    setGeneral(null);
    if (Object.keys(next).length > 0) {
      emit("error");
      return;
    }

    setBusy(true);
    try {
      await redeemPasswordReset(token, password);
      emit("success");
      setDone(true);
    } catch (error) {
      const { fields, general: message, retryAfter } = describe(error);
      setErrors(fields.newPassword ? { password: fields.newPassword } : {});
      setGeneral(message);
      if (retryAfter > 0) cooldown.start(retryAfter);
      emit("error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <AuthHeading title="Choose a new password" eyebrow="Almost there" />
      <form onSubmit={onSubmit} noValidate className="space-y-4">
        <Rise index={0}>
          <PasswordField
            label="New password"
            autoComplete="new-password"
            value={password}
            onChange={(e) => {
              setPassword(e.target.value);
              emit("keystroke");
            }}
            error={errors.password}
            hint={`At least ${MIN_PASSWORD} characters.`}
          />
          <div className="mt-2">
            <StrengthBar password={password} />
          </div>
        </Rise>
        <Rise index={1}>
          <PasswordField
            label="Repeat the password"
            autoComplete="new-password"
            value={confirm}
            onChange={(e) => {
              setConfirm(e.target.value);
              emit("keystroke");
            }}
            error={errors.confirm}
          />
        </Rise>
        {general && (
          <p role="alert" className="text-sm text-coral">
            {general}
          </p>
        )}
        <Rise index={2}>
          <SubmitButton busy={busy} busyText="Saving" label="Change password" cooldown={cooldown} />
        </Rise>
      </form>
      <Rise index={3}>
        <Link to="/forgot-password" className="text-sm text-violet underline">
          Link expired? How to get a new one
        </Link>
      </Rise>
    </div>
  );
}
