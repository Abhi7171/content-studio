export const STATUS_LABEL: Record<string, string> = {
  idea: "Idea", scripting: "Writing script", script_qa: "Script QA", voice: "Voice", render: "Rendering",
  video_qa: "Video QA", awaiting_approval: "Awaiting approval", changes_requested: "Changes requested",
  approved: "Approved", scheduled: "Scheduled", publishing: "Publishing", published: "Published",
  rejected: "Rejected", failed: "Needs attention",
};
export const STATUS_TONE: Record<string, string> = {
  awaiting_approval: "bg-amber-100 text-amber-900", changes_requested: "bg-amber-50 text-amber-800",
  approved: "bg-blue-100 text-blue-900", scheduled: "bg-blue-100 text-blue-900",
  published: "bg-emerald-100 text-emerald-900", failed: "bg-red-100 text-red-900", rejected: "bg-zinc-200 text-zinc-700",
};
export const inr = (n: number) => "₹" + Math.round(n).toLocaleString("en-IN");
export const when = (s?: string | null) =>
  s ? new Date(s).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata" }) : "—";
export type Issue = { level: string; code: string; message: string; scene?: string | null };
