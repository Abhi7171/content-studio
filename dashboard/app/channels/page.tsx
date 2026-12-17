import { revalidatePath } from "next/cache";
import { supabase } from "@/lib/supabase/server";

async function save(form: FormData) {
  "use server";
  const sb = await supabase();
  const ppw: Record<string, number> = {};
  for (const [k, v] of form.entries()) if (k.startsWith("ppw_") && String(v) !== "") ppw[k.slice(4)] = Number(v);
  await sb.from("channels").update({ posts_per_week: ppw, external_id: String(form.get("external_id") ?? "") || null })
    .eq("id", String(form.get("id")));
  revalidatePath("/channels");
}

const GUIDE: Record<string, string> = {
  psychology: "Paper #FEFFFD · ink #101410 · accent #2F6BFF. One idea per scene, hook in frame 1, every claim sourced.",
  baby: "Cream #FFF8EC with pastels, warm ink #4A3B33. Pip, Momo, Bea, Tuck only. Short repeated lines, no flashing, no calls to action.",
};
const FMTS: Record<string, string[]> = { psychology: ["reel", "short", "long"], baby: ["song", "story", "compilation"] };

export default async function Channels() {
  const sb = await supabase();
  const { data } = await sb.from("channels").select("*").order("name");
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Channels</h1>
      {(data ?? []).length === 0 && <p className="text-sm text-zinc-500">No channels yet. Run supabase/seed.sql.</p>}
      <div className="grid gap-4 lg:grid-cols-3">
        {(data ?? []).map((c) => (
          <form key={c.id} action={save} className="card space-y-3 p-4">
            <input type="hidden" name="id" value={c.id} />
            <div><div className="font-medium">{c.name}</div><div className="text-xs text-zinc-500">{c.platform}{c.made_for_kids ? " · Made for Kids (locked)" : ""}</div></div>
            <p className="text-xs text-zinc-600">{GUIDE[c.brand]}</p>
            <div><label className="label" htmlFor={`ext-${c.id}`}>{c.platform === "youtube" ? "YouTube channel ID" : "Instagram user ID"}</label>
              <input id={`ext-${c.id}`} name="external_id" defaultValue={c.external_id ?? ""} className="input" /></div>
            <div className="label">Posts per week (ceiling)</div>
            <div className="grid grid-cols-3 gap-2">
              {FMTS[c.brand].map((f) => (
                <label key={f} className="text-xs">{f}<input name={`ppw_${f}`} type="number" step="0.5" min="0" defaultValue={c.posts_per_week?.[f] ?? ""} className="input mt-1" /></label>))}
            </div>
            <button className="btn-quiet">Save</button>
          </form>))}
      </div>
    </div>
  );
}
