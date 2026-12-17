import { STATUS_LABEL, STATUS_TONE } from "@/lib/format";
export default function Status({ s }: { s: string }) {
  return <span className={`rounded-full px-2 py-0.5 text-xs ${STATUS_TONE[s] ?? "bg-zinc-100 text-zinc-700"}`}>{STATUS_LABEL[s] ?? s}</span>;
}
