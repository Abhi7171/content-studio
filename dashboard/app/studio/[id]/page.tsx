import Status from "@/components/Status";
import QaList from "@/components/QaList";
import type { Issue } from "@/lib/format";
import { when } from "@/lib/format";
import { supabase } from "@/lib/supabase/server";

type Scene = { id: string; visual?: string; narration?: string; sound?: string; on_screen_text?: string;
  characters?: string[]; claims?: { text: string; source: string; strength?: string }[] };

export default async function Detail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const sb = await supabase();
  const { data: v } = await sb.from("videos").select("*").eq("id", id).single();
  if (!v) return <p>Not found.</p>;
  const [{ data: versions }, { data: jobs }, { data: pubs }] = await Promise.all([
    sb.from("video_versions").select("*").eq("video_id", id).order("version", { ascending: false }),
    sb.from("jobs").select("*").eq("video_id", id).order("id", { ascending: false }),
    sb.from("publications").select("*").eq("video_id", id),
  ]);
  const cur = versions?.[0];
  const scenes: Scene[] = cur?.screenplay?.scenes ?? [];
  const qa = (cur?.qa_report ?? {}) as { script?: { issues: Issue[] }; video?: { issues: Issue[] } };
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3"><h1 className="text-2xl font-semibold">{v.title}</h1><Status s={v.status} /></div>
      <div className="grid gap-6 lg:grid-cols-3">
        <section className="card space-y-4 p-4 lg:col-span-2">
          <h2 className="font-medium">Screenplay · version {cur?.version ?? "—"}</h2>
          {scenes.map((s, i) => (
            <div key={s.id} className="border-t border-zinc-100 pt-3 text-sm first:border-0 first:pt-0">
              <div className="label">Scene {i + 1} · {s.id}</div>
              <p><span className="font-medium">Narration (spoken): </span>{s.narration?.replace(/\{([^|}]+)\|([^}]+)\}/g, "$1 [says: $2]")}</p>
              <p className="text-zinc-600"><span className="font-medium text-zinc-800">Visual (never spoken): </span>{s.visual}</p>
              {s.sound && <p className="text-zinc-600"><span className="font-medium text-zinc-800">Sound: </span>{s.sound}</p>}
              {s.claims?.map((c, n) => <p key={n} className="text-xs text-zinc-500">Source ({c.strength ?? "unrated"}): <a className="underline" href={c.source}>{c.source}</a></p>)}
            </div>))}
          {cur?.narration && (<details><summary className="cursor-pointer text-sm font-medium">Exact voice-over text</summary>
            <pre className="mt-2 whitespace-pre-wrap rounded-lg bg-zinc-50 p-3 text-xs">{cur.narration}</pre></details>)}
          {cur?.subtitles_srt && (<details><summary className="cursor-pointer text-sm font-medium">Subtitles</summary>
            <pre className="mt-2 max-h-80 overflow-auto whitespace-pre-wrap rounded-lg bg-zinc-50 p-3 text-xs">{cur.subtitles_srt}</pre></details>)}
        </section>
        <div className="space-y-4">
          <div className="card space-y-3 p-4"><QaList title="Script QA" issues={qa.script?.issues ?? []} /><QaList title="Video QA" issues={qa.video?.issues ?? []} /></div>
          <div className="card p-4">
            <div className="label">Jobs</div>
            {(jobs ?? []).map((j) => (
              <div key={j.id} className="border-t border-zinc-100 py-1.5 text-xs first:border-0">
                <span className="font-medium">{j.kind}</span> · {j.status} · try {j.attempts}/{j.max_attempts}
                {j.last_error && <div className="text-red-700">{j.last_error}</div>}
              </div>))}
          </div>
          {(pubs ?? []).length > 0 && <div className="card p-4"><div className="label">Publications</div>
            {(pubs ?? []).map((p) => <div key={p.id} className="text-xs">{p.platform} · {p.status} · {p.privacy} · {when(p.published_at)} {p.url && <a className="underline" href={p.url}>open</a>}</div>)}</div>}
        </div>
      </div>
    </div>
  );
}
