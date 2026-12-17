import { supabase } from "@/lib/supabase/server";

type Row = { title: string; format: string; channel: string; views: number; minutes: number; retention: number | null; ctr: number | null; subs: number; reach: number; saves: number; shares: number };

export default async function Analytics() {
  const sb = await supabase();
  const { data } = await sb.from("videos").select("title,format,channels(name,platform),metrics(*)").eq("status", "published");
  const rows: Row[] = (data ?? []).map((v) => {
    const m = (v.metrics as Record<string, number | null>[]) ?? [];
    const sum = (k: string) => m.reduce((a, x) => a + Number(x[k] ?? 0), 0);
    const last = m.at(-1);
    const ch = v.channels as unknown as { name: string; platform: string };
    return { title: v.title, format: v.format, channel: `${ch.name} · ${ch.platform}`, views: sum("views"), minutes: sum("watch_minutes"),
      retention: last?.avg_view_pct ?? null, ctr: last?.ctr ?? null, subs: sum("subs_gained"), reach: sum("reach"), saves: sum("saves"), shares: sum("shares") };
  }).sort((a, b) => b.views - a.views);
  const byFormat = new Map<string, { n: number; views: number }>();
  for (const r of rows) { const f = byFormat.get(r.format) ?? { n: 0, views: 0 }; f.n++; f.views += r.views; byFormat.set(r.format, f); }
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Analytics</h1>
      {rows.length === 0 ? <p className="text-sm text-zinc-500">Metrics appear here once videos are published and the daily sync runs.</p> : (<>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          {[...byFormat].map(([f, s]) => <div key={f} className="card p-4"><div className="text-xs text-zinc-500">{f} · {s.n} videos</div><div className="text-xl font-semibold">{Math.round(s.views / s.n).toLocaleString("en-IN")}</div><div className="text-xs text-zinc-500">average views</div></div>)}
        </div>
        <div className="card overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-zinc-500"><tr>{["Video", "Channel", "Views", "Watch min", "Retention %", "CTR %", "Subs", "Reach", "Saves", "Shares"].map((h) => <th key={h} className="p-3 font-medium">{h}</th>)}</tr></thead>
            <tbody>{rows.map((r, i) => (
              <tr key={i} className="border-t border-zinc-100">
                <td className="p-3">{r.title}</td><td className="p-3 text-zinc-500">{r.channel}</td><td className="p-3">{r.views.toLocaleString("en-IN")}</td>
                <td className="p-3">{Math.round(r.minutes)}</td><td className="p-3">{r.retention ?? "—"}</td><td className="p-3">{r.ctr ?? "—"}</td>
                <td className="p-3">{r.subs}</td><td className="p-3">{r.reach}</td><td className="p-3">{r.saves}</td><td className="p-3">{r.shares}</td>
              </tr>))}</tbody>
          </table>
        </div></>)}
    </div>
  );
}
