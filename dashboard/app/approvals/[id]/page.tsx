import Status from "@/components/Status";
import QaList from "@/components/QaList";
import type { Issue } from "@/lib/format";
import { supabase } from "@/lib/supabase/server";
import { decide, regenerate, saveMeta } from "../actions";

type Scene = { id: string; visual?: string; narration?: string };

export default async function Review({ params, searchParams }: {
  params: Promise<{ id: string }>; searchParams: Promise<{ error?: string; saved?: string }>;
}) {
  const { id } = await params;
  const { error, saved } = await searchParams;
  const sb = await supabase();
  const { data: v } = await sb.from("videos").select("*,channels(name,platform,made_for_kids)").eq("id", id).single();
  if (!v) return <p>Not found.</p>;
  const { data: ver } = await sb.from("video_versions").select("*").eq("video_id", id).eq("version", v.current_version).single();
  const sign = async (k?: string | null) => (k ? (await sb.storage.from("media").createSignedUrl(k, 3600)).data?.signedUrl : undefined);
  const [preview, cover] = await Promise.all([sign(ver?.preview_path), sign(ver?.thumbnail_path)]);
  const ch = v.channels as { name: string; platform: string; made_for_kids: boolean };
  const qa = (ver?.qa_report ?? {}) as { script?: { issues: Issue[] }; video?: { issues: Issue[] } };
  const scenes: Scene[] = ver?.screenplay?.scenes ?? [];
  const vertical = (ver?.height ?? 0) > (ver?.width ?? 0);
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-semibold">{v.title}</h1><Status s={v.status} />
      </div>
      <p className="text-sm text-zinc-600">{ch.name} · {ch.platform} · {v.format} · version {v.current_version}{ch.made_for_kids ? " · Made for Kids" : ""}</p>
      {error && <p className="rounded-lg bg-red-50 p-3 text-sm text-red-800">{error}</p>}
      {saved && <p className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">Saved.</p>}
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div className="space-y-3">
          {preview ? (
            <video src={preview} poster={cover} controls playsInline className={`w-full rounded-xl bg-black ${vertical ? "mx-auto max-h-[75vh] w-auto" : ""}`} />
          ) : <div className="card p-8 text-sm text-zinc-500">Preview not uploaded yet.</div>}
          {cover && (<div><div className="label">Thumbnail / cover</div>{/* eslint-disable-next-line @next/next/no-img-element */}<img src={cover} alt="cover" className="w-40 rounded-lg border" /></div>)}
        </div>
        <div className="space-y-4">
          <form action={decide} className="card space-y-3 p-4">
            <input type="hidden" name="id" value={id} />
            <div><label className="label" htmlFor="note">Note (for changes or rejection)</label>
              <textarea id="note" name="note" rows={2} className="input" /></div>
            <div><label className="label" htmlFor="publish_at">Publish at (IST, optional)</label>
              <input id="publish_at" type="datetime-local" name="publish_at" className="input" /></div>
            <div className="flex flex-wrap gap-2">
              <button name="decision" value="approved" className="btn-primary">Approve</button>
              <button name="decision" value="changes_requested" className="btn-quiet">Request changes</button>
              <button name="decision" value="rejected" className="btn-quiet text-red-700">Reject</button>
            </div>
            <p className="text-xs text-zinc-500">YouTube uploads go up as private; you make them public in YouTube Studio until the API audit is approved.</p>
          </form>
          <form action={saveMeta} className="card space-y-3 p-4">
            <input type="hidden" name="id" value={id} />
            <div><label className="label" htmlFor="title">Title</label><input id="title" name="title" defaultValue={v.title} className="input" /></div>
            <div><label className="label" htmlFor="description">Description / caption</label>
              <textarea id="description" name="description" rows={6} defaultValue={v.description} className="input" /></div>
            <div><label className="label" htmlFor="tags">Tags (comma separated)</label><input id="tags" name="tags" defaultValue={(v.tags ?? []).join(", ")} className="input" /></div>
            <button className="btn-quiet">Save metadata</button>
          </form>
          <div className="card space-y-3 p-4">
            <QaList title="Script QA" issues={qa.script?.issues ?? []} />
            <QaList title="Video QA" issues={qa.video?.issues ?? []} />
          </div>
        </div>
      </div>
      <section className="card p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-medium">Scenes</h2>
          <form action={regenerate}><input type="hidden" name="id" value={id} /><input type="hidden" name="what" value="voice" />
            <button className="btn-quiet">Regenerate voice-over</button></form>
        </div>
        <ol className="space-y-3">
          {scenes.map((s) => (
            <li key={s.id} className="grid gap-2 border-t border-zinc-100 pt-3 text-sm first:border-0 md:grid-cols-[1fr_1fr_auto]">
              <div><div className="label">Narration · {s.id}</div>{s.narration?.replace(/\{([^|}]+)\|[^}]+\}/g, "$1")}</div>
              <div className="text-zinc-600"><div className="label">Visual</div>{s.visual}</div>
              <form action={regenerate}><input type="hidden" name="id" value={id} /><input type="hidden" name="what" value="scene" />
                <input type="hidden" name="scene" value={s.id} /><button className="btn-quiet text-xs">Regenerate scene</button></form>
            </li>))}
        </ol>
      </section>
    </div>
  );
}
