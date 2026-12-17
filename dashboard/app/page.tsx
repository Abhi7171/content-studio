import Link from "next/link";
import Status from "@/components/Status";
import { inr, when } from "@/lib/format";
import { supabase } from "@/lib/supabase/server";

export default async function Overview() {
  const sb = await supabase();
  const [{ data: videos }, { data: costs }, { data: settings }, { data: metrics }, { data: stats }] = await Promise.all([
    sb.from("videos").select("id,title,status,scheduled_at,format,channels(name,platform)").order("updated_at", { ascending: false }),
    sb.from("cost_events").select("usd,created_at").gte("created_at", new Date(new Date().getFullYear(), new Date().getMonth(), 1).toISOString()),
    sb.from("settings").select("*").maybeSingle(),
    sb.from("metrics").select("platform,views"),
    sb.from("channel_stats").select("channel_id,captured_on,followers,est_revenue_usd").order("captured_on", { ascending: false }),
  ]);
  const v = videos ?? [];
  const count = (s: string[]) => v.filter((x) => s.includes(x.status)).length;
  const rate = Number(settings?.usd_inr ?? 90);
  const spent = (costs ?? []).reduce((a, c) => a + Number(c.usd), 0) * rate;
  const budget = Number(settings?.monthly_budget_inr ?? 8000);
  const views = (p: string) => (metrics ?? []).filter((m) => m.platform === p).reduce((a, m) => a + Number(m.views ?? 0), 0);
  const latest = new Map<string, { followers: number | null; est_revenue_usd: number | null }>();
  for (const s of stats ?? []) if (!latest.has(s.channel_id)) latest.set(s.channel_id, s);
  const followers = [...latest.values()].reduce((a, s) => a + Number(s.followers ?? 0), 0);
  const revenue = [...latest.values()].reduce((a, s) => a + Number(s.est_revenue_usd ?? 0), 0);
  const tiles: [string, string | number][] = [
    ["Videos created", v.length], ["Awaiting approval", count(["awaiting_approval"])], ["Published", count(["published"])],
    ["In production", count(["idea", "scripting", "script_qa", "voice", "render", "video_qa", "changes_requested"])],
    ["YouTube views", views("youtube").toLocaleString("en-IN")], ["Instagram views", views("instagram").toLocaleString("en-IN")],
    ["Subscribers + followers", followers.toLocaleString("en-IN")], ["Est. revenue", revenue ? inr(revenue * rate) : "—"],
  ];
  const upcoming = v.filter((x) => x.status === "scheduled" || x.status === "approved")
    .sort((a, b) => String(a.scheduled_at).localeCompare(String(b.scheduled_at))).slice(0, 6);
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Overview</h1>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {tiles.map(([k, val]) => (
          <div key={k} className="card p-4"><div className="text-xs text-zinc-500">{k}</div><div className="mt-1 text-2xl font-semibold">{val}</div></div>
        ))}
      </div>
      <div className="card p-4">
        <div className="flex justify-between text-sm"><span>AI spend this month</span><span>{inr(spent)} of {inr(budget)}</span></div>
        <div className="mt-2 h-2 rounded bg-zinc-100"><div className="h-2 rounded bg-[#2f6bff]" style={{ width: `${Math.min(100, (spent / budget) * 100)}%` }} /></div>
        <p className="mt-2 text-xs text-zinc-500">New AI jobs stop automatically at the cap. Change it in Settings.</p>
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="card p-4">
          <h2 className="mb-3 font-medium">Publishing schedule</h2>
          {upcoming.length === 0 ? <p className="text-sm text-zinc-500">Nothing approved yet.</p> : upcoming.map((x) => (
            <div key={x.id} className="flex justify-between border-t border-zinc-100 py-2 text-sm first:border-0">
              <span className="truncate">{x.title}</span><span className="text-zinc-500">{x.scheduled_at ? when(x.scheduled_at) : "when approved"}</span>
            </div>))}
        </section>
        <section className="card p-4">
          <h2 className="mb-3 font-medium">Recent activity</h2>
          {v.slice(0, 8).map((x) => (
            <Link key={x.id} href={`/studio/${x.id}`} className="flex items-center justify-between gap-2 border-t border-zinc-100 py-2 text-sm first:border-0">
              <span className="truncate">{x.title}</span><Status s={x.status} />
            </Link>))}
        </section>
      </div>
    </div>
  );
}
