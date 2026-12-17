-- From Supabase's security advisor: no anonymous access to the approve function,
-- worker-only functions closed to the API, fixed search_path on every function.
revoke execute on function public.decide_video(uuid, public.decision, text, timestamptz) from anon;
revoke execute on function public.claim_job(text, public.job_kind[]), public.complete_job(bigint, jsonb), public.fail_job(bigint, text),
  public.requeue_stale_jobs(interval), public.month_spend_inr(uuid), public.budget_left_inr(uuid) from anon, authenticated;
alter function public.has_approval(uuid, int) set search_path = public;
alter function public.touch_updated_at() set search_path = public;
alter function public.similar_topics(uuid, text, real) set search_path = public;
alter function public.month_spend_inr(uuid) set search_path = public;
alter function public.budget_left_inr(uuid) set search_path = public;
alter function public.guard_approval() set search_path = public;
alter function public.guard_video_status() set search_path = public;
alter function public.guard_publish_job() set search_path = public;
alter function public.guard_publication() set search_path = public;
alter function public.claim_job(text, public.job_kind[]) set search_path = public;
alter function public.complete_job(bigint, jsonb) set search_path = public;
alter function public.fail_job(bigint, text) set search_path = public;
alter function public.requeue_stale_jobs(interval) set search_path = public;
