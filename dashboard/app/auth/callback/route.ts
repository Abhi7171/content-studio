import { NextResponse, type NextRequest } from "next/server";
import type { EmailOtpType } from "@supabase/supabase-js";
import { supabase } from "@/lib/supabase/server";
import { siteOrigin } from "@/lib/site";

export async function GET(req: NextRequest) {
  const origin = siteOrigin(req.headers);
  const p = req.nextUrl.searchParams;
  const fail = (msg: string) => NextResponse.redirect(`${origin}/login?error=${encodeURIComponent(msg)}`);
  if (p.get("error_description")) return fail(p.get("error_description")!);
  const sb = await supabase();
  const code = p.get("code");
  const tokenHash = p.get("token_hash");
  if (code) {
    const { error } = await sb.auth.exchangeCodeForSession(code);
    if (error) return fail("This sign-in link must be opened in the same browser you requested it from. Request a new one here.");
  } else if (tokenHash) {
    const { error } = await sb.auth.verifyOtp({ token_hash: tokenHash, type: (p.get("type") ?? "email") as EmailOtpType });
    if (error) return fail(error.message);
  } else {
    // Errors from Supabase arrive in the URL #fragment, which the server never sees: let the login page read it.
    return NextResponse.redirect(`${origin}/login`);
  }
  return NextResponse.redirect(`${origin}/`);
}
