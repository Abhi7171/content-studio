"use client";
import { useEffect, useState } from "react";
import { browserClient } from "@/lib/supabase/client";

const FRIENDLY: Record<string, string> = {
  otp_expired: "That sign-in link has expired or was already used. Each link works once, and only the newest one works. Request a new link below.",
  access_denied: "Sign-in was refused. Request a new link below.",
};

export default function Login() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [err, setErr] = useState("");

  useEffect(() => {
    // Supabase reports link errors in the #fragment; our callback reports them as ?error=
    const hash = new URLSearchParams(window.location.hash.slice(1));
    const query = new URLSearchParams(window.location.search);
    const code = hash.get("error_code");
    const msg = (code && FRIENDLY[code]) || hash.get("error_description") || query.get("error");
    if (msg) setErr(msg.replace(/\+/g, " "));
    // An invite link can land here already signed in (#access_token=...): pass the session to the app.
    if (hash.get("access_token") && hash.get("refresh_token")) {
      browserClient().auth.setSession({ access_token: hash.get("access_token")!, refresh_token: hash.get("refresh_token")! })
        .then(({ error }) => { if (!error) window.location.replace("/"); else setErr(error.message); });
    }
  }, []);

  async function send(e: React.FormEvent) {
    e.preventDefault();
    setErr("");
    const { error } = await browserClient().auth.signInWithOtp({
      email, options: { emailRedirectTo: `${window.location.origin}/auth/callback`, shouldCreateUser: false },
    });
    if (error) setErr(error.message); else setSent(true);
  }
  return (
    <div className="mx-auto mt-24 max-w-sm p-6">
      <h1 className="text-xl font-semibold">Content Studio</h1>
      {err && <p className="mt-4 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">{err}</p>}
      {sent ? (
        <p className="mt-4 text-sm text-zinc-600">
          Check your email and tap the newest link once. Open it in this same browser.
        </p>
      ) : (
        <form onSubmit={send} className="mt-6 space-y-3">
          <label className="label" htmlFor="email">Email</label>
          <input id="email" className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          <button className="btn-primary w-full">Email me a sign-in link</button>
        </form>
      )}
    </div>
  );
}
