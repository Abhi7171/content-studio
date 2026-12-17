import Link from "next/link";
import { when } from "@/lib/format";
import { supabase } from "@/lib/supabase/server";

export default async function Approvals() {
  const sb = await supabase();
  const { data } = await sb.from("videos").select("id,title,format,updated_at,channels(name,platform)")
    .eq("status", "awaiting_approval").order("updated_at");
  return (
    <div>
      <h1 className="text-2xl font-semibold">Approval centre</h1>
      <p className="mt-1 text-sm text-zinc-600">Every video here passed automated QA. Nothing is published until you approve it.</p>
      <div className="mt-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {(data ?? []).length === 0 && <p className="text-sm text-zinc-500">Nothing waiting for you.</p>}
        {(data ?? []).map((v) => {
          const ch = v.channels as unknown as { name: string; platform: string } | null;
          return (
            <Link key={v.id} href={`/approvals/${v.id}`} className="card block p-4 hover:border-[#2f6bff]">
              <div className="text-xs text-zinc-500">{ch?.name} · {ch?.platform} · {v.format}</div>
              <div className="mt-1 font-medium">{v.title}</div>
              <div className="mt-2 text-xs text-zinc-500">Ready {when(v.updated_at)}</div>
            </Link>);
        })}
      </div>
    </div>
  );
}
