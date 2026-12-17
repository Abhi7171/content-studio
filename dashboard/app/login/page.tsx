"use client";
import { useState } from "react";
import { browserClient } from "@/lib/supabase/client";

export default function Login() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [err, setErr] = useState("");
  async function send(e: React.FormEvent) {
    e.preventDefault();
    const { error } = await browserClient().auth.signInWithOtp({
      email, options: { emailRedirectTo: `${location.origin}/auth/callback`, shouldCreateUser: false },
    });
    if (error) setErr(error.message); else setSent(true);
  }
  return (
    <div className="mx-auto mt-24 max-w-sm p-6">
      <h1 className="text-xl font-semibold">Content Studio</h1>
      {sent ? (
        <p className="mt-4 text-sm text-zinc-600">Check your email for the sign-in link.</p>
      ) : (
        <form onSubmit={send} className="mt-6 space-y-3">
          <label className="label" htmlFor="email">Email</label>
          <input id="email" className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          <button className="btn-primary w-full">Email me a sign-in link</button>
          {err && <p className="text-sm text-red-700">{err}</p>}
        </form>
      )}
    </div>
  );
}
