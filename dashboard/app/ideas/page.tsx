import { supabase } from "@/lib/supabase/server";
import { addTopic, approveTopic, rejectTopic } from "./actions";

const FORMATS: Record<string, string[]> = { psychology: ["reel", "short", "long"], baby: ["song", "story", "compilation"] };

export default async function Ideas({ searchParams }: { searchParams: Promise<{ dupe?: string; title?: string; channel?: string; error?: string }> }) {
  const sp = await searchParams;
  const sb = await supabase();
  const [{ data: channels }, { data: topics }, { data: perf }] = await Promise.all([
    sb.from("channels").select("id,name,platform,brand").order("name"),
    sb.from("topics").select("*").in("status", ["proposed", "approved"]).order("created_at"),
    sb.from("videos").select("title,status,metrics(views,avg_view_pct)").eq("status", "published"),
  ]);
  const byChannel = new Map((channels ?? []).map((c) => [c.id, c]));
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Content ideas</h1>
      {sp.error && <p className="rounded-lg bg-red-50 p-3 text-sm text-red-800">{sp.error}</p>}
      <form action={addTopic} className="card grid gap-3 p-4 md:grid-cols-2">
        <div><label className="label" htmlFor="channel_id">Channel</label>
          <select id="channel_id" name="channel_id" className="input" defaultValue={sp.channel}>
            {(channels ?? []).map((c) => <option key={c.id} value={c.id}>{c.name} · {c.platform}</option>)}
          </select></div>
        <div><label className="label" htmlFor="title">Topic</label><input id="title" name="title" required defaultValue={sp.title} className="input" /></div>
        <div><label className="label" htmlFor="angle">What makes it distinct</label><input id="angle" name="angle" className="input" /></div>
        <div><label className="label" htmlFor="evidence">Study / source to verify</label><input id="evidence" name="evidence" className="input" /></div>
        {sp.dupe && (
          <div className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900 md:col-span-2">
            Similar topics already exist: {sp.dupe}. <label><input type="checkbox" name="force" value="1" /> Add anyway</label>
          </div>)}
        <div className="md:col-span-2"><button className="btn-primary">Add idea</button></div>
      </form>
      <div className="card divide-y divide-zinc-100">
        {(topics ?? []).length === 0 && <p className="p-4 text-sm text-zinc-500">No open ideas. Load the first 90 from supabase/seed_topics.sql.</p>}
        {(topics ?? []).map((t) => {
          const c = byChannel.get(t.channel_id);
          return (
            <div key={t.id} className="flex flex-col gap-2 p-4 md:flex-row md:items-center md:justify-between">
              <div className="min-w-0">
                <div className="text-xs text-zinc-500">{c?.name} · {c?.platform}{t.series ? ` · ${t.series}` : ""}</div>
                <div className="font-medium">{t.title}</div>
                {t.evidence && <div className="text-xs text-zinc-500">Verify: {t.evidence}</div>}
              </div>
              <div className="flex shrink-0 gap-2">
                <form action={approveTopic} className="flex gap-2">
                  <input type="hidden" name="id" value={t.id} />
                  <select name="format" className="input w-28" aria-label="format">
                    {(FORMATS[c?.brand ?? "psychology"]).map((f) => <option key={f}>{f}</option>)}
                  </select>
                  <button className="btn-primary">Produce</button>
                </form>
                <form action={rejectTopic}><input type="hidden" name="id" value={t.id} /><button className="btn-quiet">Drop</button></form>
              </div>
            </div>);
        })}
      </div>
      <section className="card p-4">
        <h2 className="mb-2 font-medium">Performance history</h2>
        {(perf ?? []).length === 0 ? <p className="text-sm text-zinc-500">No published videos yet.</p> :
          (perf ?? []).map((p, i) => {
            const m = (p.metrics as { views: number }[] | null) ?? [];
            return <div key={i} className="flex justify-between py-1 text-sm"><span className="truncate">{p.title}</span>
              <span>{m.reduce((a, x) => a + Number(x.views ?? 0), 0).toLocaleString("en-IN")} views</span></div>;
          })}
      </section>
    </div>
  );
}
