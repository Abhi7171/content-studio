"use server";
import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { supabase } from "@/lib/supabase/server";

/** Runs as YOU (your session), so the database accepts the approval. */
export async function decide(form: FormData) {
  const id = String(form.get("id"));
  const decision = String(form.get("decision"));
  const note = String(form.get("note") ?? "") || null;
  const at = String(form.get("publish_at") ?? "");
  const sb = await supabase();
  const { error } = await sb.rpc("decide_video", {
    p_video: id, p_decision: decision, p_note: note,
    p_publish_at: at ? new Date(at + ":00+05:30").toISOString() : null,
  });
  if (error) redirect(`/approvals/${id}?error=${encodeURIComponent(error.message)}`);
  revalidatePath("/", "layout");
  redirect("/approvals");
}

export async function saveMeta(form: FormData) {
  const id = String(form.get("id"));
  const sb = await supabase();
  const tags = String(form.get("tags") ?? "").split(",").map((t) => t.trim()).filter(Boolean);
  const { error } = await sb.from("videos").update({
    title: String(form.get("title")), description: String(form.get("description")), tags,
  }).eq("id", id);
  redirect(`/approvals/${id}${error ? `?error=${encodeURIComponent(error.message)}` : "?saved=1"}`);
}

export async function regenerate(form: FormData) {
  const id = String(form.get("id"));
  const what = String(form.get("what")); // "script" | "voice" | "scene"
  const scene = String(form.get("scene") ?? "");
  const sb = await supabase();
  const { data: v } = await sb.from("videos").select("owner,current_version").eq("id", id).single();
  if (!v) redirect("/approvals");
  const note = what === "scene" ? `Regenerate only scene "${scene}"; keep every other scene unchanged.`
    : what === "voice" ? "Regenerate the voice-over only; the script is unchanged." : String(form.get("note") ?? "Rewrite");
  const { error } = await sb.from("jobs").insert({
    owner: v.owner, video_id: id, kind: what === "voice" ? "render" : "script",
    payload: what === "voice" ? { version: v.current_version, voice_only: true } : { revise_from: v.current_version, note },
  });
  await sb.from("videos").update({ status: what === "voice" ? "render" : "changes_requested" }).eq("id", id);
  revalidatePath("/", "layout");
  redirect(error ? `/approvals/${id}?error=${encodeURIComponent(error.message)}` : "/approvals");
}
