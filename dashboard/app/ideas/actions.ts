"use server";
import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { supabase } from "@/lib/supabase/server";

export async function addTopic(form: FormData) {
  const sb = await supabase();
  const channel = String(form.get("channel_id"));
  const title = String(form.get("title")).trim();
  const force = form.get("force") === "1";
  if (!force) {
    const { data: dupes } = await sb.rpc("similar_topics", { p_channel: channel, p_title: title });
    if (dupes && dupes.length) {
      const list = dupes.map((d: { title: string }) => d.title).join(" | ");
      redirect(`/ideas?dupe=${encodeURIComponent(list)}&title=${encodeURIComponent(title)}&channel=${channel}`);
    }
  }
  await sb.from("topics").insert({
    channel_id: channel, title, angle: String(form.get("angle") ?? "") || null,
    series: String(form.get("series") ?? "") || null, evidence: String(form.get("evidence") ?? "") || null,
  });
  revalidatePath("/ideas");
  redirect("/ideas");
}

/** Approving a topic starts production: a video row plus a research job. */
export async function approveTopic(form: FormData) {
  const sb = await supabase();
  const id = String(form.get("id"));
  const fmt = String(form.get("format"));
  const { data: t } = await sb.from("topics").select("*").eq("id", id).single();
  if (!t) redirect("/ideas");
  const { data: v, error } = await sb.from("videos").insert({
    channel_id: t.channel_id, topic_id: t.id, format: fmt, title: t.title, status: "idea",
  }).select().single();
  if (error || !v) redirect(`/ideas?error=${encodeURIComponent(error?.message ?? "failed")}`);
  await sb.from("jobs").insert({ owner: v.owner, video_id: v.id, kind: "research" });
  await sb.from("topics").update({ status: "used" }).eq("id", id);
  revalidatePath("/", "layout");
  redirect("/studio");
}

export async function rejectTopic(form: FormData) {
  const sb = await supabase();
  await sb.from("topics").update({ status: "rejected" }).eq("id", String(form.get("id")));
  revalidatePath("/ideas");
  redirect("/ideas");
}
