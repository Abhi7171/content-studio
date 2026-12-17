import Link from "next/link";
import Status from "@/components/Status";
import { supabase } from "@/lib/supabase/server";

const STAGES = ["idea", "scripting", "script_qa", "render", "video_qa", "awaiting_approval", "changes_requested", "approved", "scheduled", "published", "failed"];

export default async function Studio() {
  const sb = await supabase();
  const [{ data: videos }, { data: jobs }] = await Promise.all([
    sb.from("videos").select("id,title,status,format,current_version,channels(name)").order("updated_at", { ascending: false }),
    sb.from("jobs").select("id,video_id,kind,status,attempts,last_error,run_after").in("status", ["queued", "running", "failed"]).order("id", { ascending: false }).limit(50),
  ]);
  const jobFor = new Map<string, { kind: string; status: string; last_error: string | null }>();
  for (const j of jobs ?? []) if (j.video_id && !jobFor.has(j.video_id)) jobFor.set(j.video_id, j);
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Production studio</h1>
      {STAGES.map((s) => {
        const list = (videos ?? []).filter((v) => v.status === s);
        if (!list.length) return null;
        return (
          <section key={s}>
            <div className="mb-2"><Status s={s} /> <span className="text-sm text-zinc-500">{list.length}</span></div>
            <div className="card divide-y divide-zinc-100">
              {list.map((v) => {
                const j = jobFor.get(v.id);
                return (
                  <Link key={v.id} href={s === "awaiting_approval" ? `/approvals/${v.id}` : `/studio/${v.id}`} className="flex items-center justify-between gap-3 p-3 text-sm hover:bg-zinc-50">
                    <span className="min-w-0 truncate">{v.title} <span className="text-zinc-400">· {(v.channels as unknown as { name: string } | null)?.name} · {v.format} · v{v.current_version}</span></span>
                    {j && <span className={`shrink-0 text-xs ${j.status === "failed" ? "text-red-700" : "text-zinc-500"}`}>{j.kind} {j.status}</span>}
                  </Link>);
              })}
            </div>
          </section>);
      })}
    </div>
  );
}
