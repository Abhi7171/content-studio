"use client";
import { useEffect, useState } from "react";
import { browserClient } from "@/lib/supabase/client";

const FRIENDLY: Record<string, string> = {
  otp_expired: "That sign-in link has expired or was already used. Only the newest link works, once.",
  access_denied: "Sign-in was refused. Request a new link below.",
};
const COOLDOWN_S = 60;

function friendly(msg: string) {
  if (/rate limit/i.test(msg))
    return "Supabase's free email service sends only 2 sign-in emails per hour for the whole project. Wait about an hour, then request one email and use only that one.";
  return msg;
}

export default function Login() {
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [wait, setWait] = useState(0);

  useEffect(() => {
    const hash = new URLSearchParams(window.location.hash.slice(1));
    const query = new URLSearchParams(window.location.search);
    const c = hash.get("error_code");
    const msg = (c && FRIENDLY[c]) || hash.get("error_description") || query.get("error");
    if (msg) setErr(friendly(msg.replace(/\+/g, " ")));
    if (hash.get("access_token") && hash.get("refresh_token")) {
      browserClient().auth.setSession({ access_token: hash.get("access_token")!, refresh_token: hash.get("refresh_token")! })
        .then(({ error }) => { if (!error) window.location.replace("/"); else setErr(error.message); });
    }
    const saved = localStorageGet("login_email");
    if (saved) setEmail(saved);
  }, []);

  useEffect(() => {
    if (wait <= 0) return;
    const t = setTimeout(() => setWait(wait - 1), 1000);
    return () => clearTimeout(t);
  }, [wait]);

  async function send(e: React.FormEvent) {
    e.preventDefault();
    if (busy || wait > 0) return;
    setBusy(true); setErr("");
    localStorageSet("login_email", email);
    const { error } = await browserClient().auth.signInWithOtp({
      email, options: { emailRedirectTo: `${window.location.origin}/auth/callback`, shouldCreateUser: false },
    });
    setBusy(false);
    if (error) setErr(friendly(error.message));
    else { setSent(true); setWait(COOLDOWN_S); }
  }

  async function verify(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setErr("");
    const { error } = await browserClient().auth.verifyOtp({ email, token: code.trim(), type: "email" });
    setBusy(false);
    if (error) setErr(friendly(error.message)); else window.location.replace("/");
  }

  return (
    <div className="mx-auto mt-24 max-w-sm p-6">
      <h1 className="text-xl font-semibold">Content Studio</h1>
      {err && <p className="mt-4 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">{err}</p>}
      <form onSubmit={send} className="mt-6 space-y-3">
        <label className="label" htmlFor="email">Email</label>
        <input id="email" className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        <button className="btn-primary w-full" disabled={busy || wait > 0}>
          {wait > 0 ? `Email sent — you can resend in ${wait}s` : sent ? "Send a new email" : "Email me a sign-in link"}
        </button>
      </form>
      {sent && (
        <form onSubmit={verify} className="mt-6 space-y-3 border-t border-zinc-200 pt-6">
          <p className="text-sm text-zinc-600">Tap the newest link in the email once, in this browser. If the email shows a 6-digit code instead, enter it here:</p>
          <input aria-label="code" className="input tracking-widest" inputMode="numeric" autoComplete="one-time-code"
            maxLength={8} value={code} onChange={(e) => setCode(e.target.value)} placeholder="123456" />
          <button className="btn-quiet w-full" disabled={busy || code.trim().length < 6}>Sign in with code</button>
        </form>
      )}
    </div>
  );
}

function localStorageGet(k: string) { try { return window.localStorage.getItem(k); } catch { return null; } }
function localStorageSet(k: string, v: string) { try { window.localStorage.setItem(k, v); } catch { /* private mode */ } }
