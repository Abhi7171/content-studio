import "./globals.css";
import type { Metadata, Viewport } from "next";
import Nav from "@/components/Nav";
import Setup from "@/components/Setup";
import { configured, supabase } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "Content Studio" };
export const viewport: Viewport = { width: "device-width", initialScale: 1 };
export const dynamic = "force-dynamic";

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  if (!configured()) return (<html lang="en"><body><Setup /></body></html>);
  const sb = await supabase();
  const { data: { user } } = await sb.auth.getUser();
  let pending = 0;
  if (user) {
    const { count } = await sb.from("videos").select("id", { count: "exact", head: true }).eq("status", "awaiting_approval");
    pending = count ?? 0;
  }
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">
        {user ? (
          <div className="flex min-h-screen">
            <Nav pending={pending} />
            <main className="min-w-0 flex-1 p-4 pb-24 md:p-8">{children}</main>
          </div>
        ) : (children)}
      </body>
    </html>
  );
}
