export default function Setup() {
  return (
    <div className="mx-auto max-w-xl p-8">
      <h1 className="text-xl font-semibold">Connect Supabase to start</h1>
      <p className="mt-2 text-sm text-zinc-600">
        Set <code>NEXT_PUBLIC_SUPABASE_URL</code> and <code>NEXT_PUBLIC_SUPABASE_ANON_KEY</code> in Railway
        (Variables tab), then redeploy. See <code>docs/SETUP.md</code>.
      </p>
    </div>
  );
}
