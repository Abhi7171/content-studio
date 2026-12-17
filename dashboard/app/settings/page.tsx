import { revalidatePath } from "next/cache";
import { supabase } from "@/lib/supabase/server";

async function save(form: FormData) {
  "use server";
  const sb = await supabase();
  const { data: { user } } = await sb.auth.getUser();
  await sb.from("settings").upsert({
    owner: user!.id, monthly_budget_inr: Number(form.get("budget")), usd_inr: Number(form.get("usd_inr")),
    default_model: String(form.get("default_model")), check_model: String(form.get("check_model")), updated_at: new Date().toISOString(),
  });
  revalidatePath("/settings");
}

const CONNECTIONS: [string, string][] = [
  ["Claude API", "ANTHROPIC_API_KEY"], ["Supabase service key (worker only)", "SUPABASE_SERVICE_ROLE_KEY"],
  ["YouTube OAuth", "YOUTUBE_REFRESH_TOKEN"], ["Instagram Graph API", "IG_ACCESS_TOKEN"], ["Voice (ElevenLabs)", "ELEVENLABS_API_KEY"],
];

export default async function Settings() {
  const sb = await supabase();
  const { data: s } = await sb.from("settings").select("*").maybeSingle();
  return (
    <div className="max-w-2xl space-y-6">
      <h1 className="text-2xl font-semibold">Settings</h1>
      <form action={save} className="card grid gap-4 p-4 sm:grid-cols-2">
        <div><label className="label" htmlFor="budget">Monthly AI budget (₹)</label><input id="budget" name="budget" type="number" defaultValue={s?.monthly_budget_inr ?? 8000} className="input" /></div>
        <div><label className="label" htmlFor="usd_inr">₹ per US$</label><input id="usd_inr" name="usd_inr" type="number" step="0.1" defaultValue={s?.usd_inr ?? 90} className="input" /></div>
        <div><label className="label" htmlFor="default_model">Writing model</label>
          <select id="default_model" name="default_model" defaultValue={s?.default_model ?? "claude-sonnet-5-5"} className="input">
            <option value="claude-sonnet-5-5">Claude Sonnet 5.5 ($2 / $10 per M tokens)</option>
            <option value="claude-opus-5-5">Claude Opus 5.5 ($4 / $20 per M tokens)</option></select></div>
        <div><label className="label" htmlFor="check_model">Checking model</label>
          <select id="check_model" name="check_model" defaultValue={s?.check_model ?? "claude-haiku-5-5"} className="input">
            <option value="claude-haiku-5-5">Claude Haiku 5.5 ($0.10 / $0.50)</option>
            <option value="claude-sonnet-5-5">Claude Sonnet 5.5 ($2 / $10)</option></select></div>
        <div className="sm:col-span-2"><button className="btn-primary">Save</button></div>
      </form>
      <section className="card p-4">
        <h2 className="font-medium">Connections</h2>
        <p className="mt-1 text-xs text-zinc-500">API keys live only in Railway environment variables on the worker, never in this page or the browser.</p>
        <ul className="mt-3 space-y-1 text-sm">
          {CONNECTIONS.map(([name, env]) => <li key={env} className="flex justify-between"><span>{name}</span><code className="text-xs text-zinc-500">{env}</code></li>)}
        </ul>
      </section>
    </div>
  );
}
