import Link from "next/link";
const items = [
  ["/", "Overview"], ["/approvals", "Approvals"], ["/ideas", "Ideas"], ["/studio", "Studio"],
  ["/channels", "Channels"], ["/analytics", "Analytics"], ["/settings", "Settings"],
] as const;
export default function Nav({ pending }: { pending: number }) {
  return (
    <>
      <aside className="hidden w-56 shrink-0 border-r border-zinc-200 bg-white p-4 md:block">
        <div className="mb-6 px-2 text-sm font-semibold">Content Studio</div>
        <nav className="space-y-1">
          {items.map(([href, label]) => (
            <Link key={href} href={href} className="flex items-center justify-between rounded-lg px-2 py-2 text-sm hover:bg-zinc-100">
              {label}
              {label === "Approvals" && pending > 0 && (
                <span className="rounded-full bg-[#2f6bff] px-2 text-xs text-white">{pending}</span>
              )}
            </Link>
          ))}
        </nav>
      </aside>
      <nav className="fixed inset-x-0 bottom-0 z-10 flex justify-around border-t border-zinc-200 bg-white py-2 md:hidden">
        {items.slice(0, 5).map(([href, label]) => (
          <Link key={href} href={href} className="relative px-2 py-1 text-xs">
            {label}
            {label === "Approvals" && pending > 0 && (
              <span className="absolute -right-1 -top-1 rounded-full bg-[#2f6bff] px-1.5 text-[10px] text-white">{pending}</span>
            )}
          </Link>
        ))}
      </nav>
    </>
  );
}
