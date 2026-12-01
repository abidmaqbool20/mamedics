"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { safeNextPath } from "../../lib/login-return-path";
import { Button, Card, CardContent, Input, Label, cn } from "@openbooks/ui";
import { BRAND } from "../../lib/brand";

/** The MA Medics M mark, scaled in above the sign-in card. */
function HeroBook({ className }: { className?: string }) {
  return (
    // eslint-disable-next-line @next/next/no-img-element -- static brand asset, no optimization needed
    <img
      src="/brand/ma-medics-mark.png"
      alt={BRAND.company}
      width={256}
      height={256}
      className={cn("login-book brand-mark-in", className)}
    />
  );
}

function LoginForm() {
  const t = useTranslations("login");
  const tCommon = useTranslations("common");
  const router = useRouter();
  const params = useSearchParams();
  const nextPath = safeNextPath(params.get("next"));
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [mfaCode, setMfaCode] = useState("");
  const [mfaRequired, setMfaRequired] = useState(params.get("mfa") === "1");
  const [oidc, setOidc] = useState<{ enabled: boolean; label: string }>({
    enabled: false,
    label: "",
  });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Surface an SSO failure on arrival, during render (same committed value, no
  // extra render). Keyed on the error param and translator, like the fetch
  // below — a later submit still owns the error state afterwards.
  const ssoErrorParam = params.get("error");
  const [prevSsoErrorKey, setPrevSsoErrorKey] = useState(() => ({ param: ssoErrorParam, t }));
  if (prevSsoErrorKey.param !== ssoErrorParam || prevSsoErrorKey.t !== t) {
    setPrevSsoErrorKey({ param: ssoErrorParam, t });
    if (ssoErrorParam === "sso") setError(t("ssoFailed"));
  }

  useEffect(() => {
    let active = true;
    fetch("/api/auth/methods", { cache: "no-store" })
      .then((response) => (response.ok ? response.json() : null))
      .then((methods) => {
        if (active && methods?.oidc)
          setOidc({ enabled: true, label: methods.oidcLabel || t("sso") });
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [params, t]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await fetch("/api/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(mfaRequired ? { mfaCode } : { email, password }),
      });
      if (res.status === 202) {
        setMfaRequired(true);
        setPassword("");
      } else if (res.ok) {
        router.push(nextPath);
        router.refresh();
      } else if (res.status === 429) {
        const retryAfter = Number(res.headers.get("Retry-After") ?? 0);
        setError(
          retryAfter > 0 ? t("tooManyAttempts", { seconds: retryAfter }) : t("busyTryAgain"),
        );
      } else if (res.status === 401) {
        setError(mfaRequired ? t("invalidMfa") : t("invalidCredentials"));
      } else {
        // Origin refusals and server failures are not credential verdicts.
        setError(t("signInUnavailable"));
      }
    } catch {
      setError(t("signInUnavailable"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login-rise-in relative w-full max-w-sm">
      {/* The large book opens above the card and overlaps down onto its top. */}
      <div className="pointer-events-none absolute inset-x-0 -top-[6.5rem] z-20 flex justify-center">
        <HeroBook className="h-36 w-auto drop-shadow-md" />
      </div>

      <Card className="w-full rounded-3xl border-slate-200/80 shadow-xl shadow-slate-900/5 dark:border-slate-800 dark:shadow-black/30">
        <CardContent className="px-8 pb-8 pt-24">
          <div className="mb-7 text-center">
            <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
              MA <span className="text-violet-600 dark:text-violet-400">Medics</span>
            </h1>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{t("tagline")}</p>
          </div>

          <form onSubmit={submit} className="space-y-4">
            {mfaRequired ? (
              <div className="space-y-2">
                <Label htmlFor="mfa-code">{t("mfaCode")}</Label>
                <Input
                  id="mfa-code"
                  autoComplete="one-time-code"
                  autoFocus
                  required
                  value={mfaCode}
                  onChange={(e) => setMfaCode(e.target.value)}
                  placeholder={t("mfaPlaceholder")}
                  className="h-11 font-mono tracking-wider"
                />
                <p className="text-xs text-slate-500 dark:text-slate-400">{t("mfaHelp")}</p>
              </div>
            ) : (
              <>
                <div className="space-y-1.5">
                  <Label htmlFor="email">{tCommon("labels.email")}</Label>
                  <Input
                    id="email"
                    type="email"
                    autoComplete="email"
                    autoFocus
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="h-11"
                  />
                </div>
                <div className="space-y-1.5">
                  <div className="flex items-baseline justify-between">
                    <Label htmlFor="password">{t("password")}</Label>
                    <Link
                      href="/login/reset"
                      className="text-xs text-slate-500 hover:text-teal-700 dark:text-slate-400 dark:hover:text-teal-300"
                    >
                      {t("forgotPassword")}
                    </Link>
                  </div>
                  <Input
                    id="password"
                    type="password"
                    autoComplete="current-password"
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="h-11"
                  />
                </div>
              </>
            )}
            {error ? (
              <p className="text-sm text-red-600 dark:text-red-400" role="alert">
                {error}
              </p>
            ) : null}
            <Button type="submit" disabled={busy} className="h-11 w-full text-base font-semibold">
              {busy ? t("signingIn") : mfaRequired ? t("verify") : t("signIn")}
            </Button>
            {!mfaRequired && oidc.enabled ? (
              <>
                <div className="flex items-center gap-3 text-xs uppercase tracking-wider text-slate-400">
                  <span className="h-px flex-1 bg-slate-200 dark:bg-slate-700" />
                  {t("or")}
                  <span className="h-px flex-1 bg-slate-200 dark:bg-slate-700" />
                </div>
                <a
                  href={`/api/auth/oidc/start?next=${encodeURIComponent(nextPath)}`}
                  className="flex h-11 w-full items-center justify-center rounded-md border border-slate-300 bg-white px-4 text-sm font-semibold text-slate-900 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-white dark:hover:bg-slate-800"
                >
                  {oidc.label}
                </a>
              </>
            ) : null}
          </form>
        </CardContent>
      </Card>
      <p className="mt-5 text-center text-xs text-slate-500 dark:text-slate-400">
        {BRAND.product} · Based on{" "}
        <a
          className="underline underline-offset-2 hover:text-slate-700 dark:hover:text-slate-200"
          href={BRAND.upstream.url}
          target="_blank"
          rel="noopener noreferrer"
        >
          {BRAND.upstream.name}
        </a>{" "}
        ({BRAND.upstream.license}) ·{" "}
        <a
          className="underline underline-offset-2 hover:text-slate-700 dark:hover:text-slate-200"
          href={BRAND.sourceUrl}
          target="_blank"
          rel="noopener noreferrer"
        >
          Source code
        </a>
      </p>
    </div>
  );
}

export default function Login() {
  return (
    <main className="grid h-full min-h-screen place-items-center bg-gradient-to-b from-white to-slate-100 p-4 pt-32 dark:from-slate-950 dark:to-slate-900">
      {/* LoginForm reads useSearchParams, so it suspends on the CSR bailout.
          Without a fallback that boundary renders NOTHING, leaving a bare
          gradient until hydration finishes. Draw the same shell meanwhile so
          the page never appears half-loaded. */}
      <Suspense fallback={<LoginShell />}>
        <LoginForm />
      </Suspense>
    </main>
  );
}

/** Static twin of LoginForm's chrome, shown while the form boundary resolves. */
function LoginShell() {
  return (
    <div className="relative w-full max-w-sm">
      <div className="pointer-events-none absolute inset-x-0 -top-[6.5rem] z-20 flex justify-center">
        <HeroBook className="h-36 w-auto drop-shadow-md" />
      </div>
      <Card className="w-full rounded-3xl border-slate-200/80 shadow-xl shadow-slate-900/5 dark:border-slate-800 dark:shadow-black/30">
        <CardContent className="px-8 pb-8 pt-24">
          <div className="mb-7 text-center">
            <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
              MA <span className="text-violet-600 dark:text-violet-400">Medics</span>
            </h1>
          </div>
          <div className="space-y-4" aria-hidden>
            <div className="h-11 rounded-md bg-slate-100 dark:bg-slate-800" />
            <div className="h-11 rounded-md bg-slate-100 dark:bg-slate-800" />
            <div className="h-11 rounded-md bg-slate-200 dark:bg-slate-700" />
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
