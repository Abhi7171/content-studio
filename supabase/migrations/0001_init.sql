-- Content Studio: core schema
-- Runs on Supabase Postgres (auth.uid() and roles come from Supabase).
-- The approval gate lives here, in the database, so no application bug
-- or AI worker can publish without a human approval row.

create extension if not exists pg_trgm;
create extension if not exists pgcrypto;

-- ---------------------------------------------------------------- types
create type brand_kind   as enum ('baby', 'psychology');
create type platform     as enum ('youtube', 'instagram');
create type video_format as enum ('long', 'short', 'reel', 'song', 'compilation', 'story');
create type video_status as enum (
  'idea', 'scripting', 'script_qa', 'voice', 'render', 'video_qa',
  'awaiting_approval', 'changes_requested', 'approved', 'scheduled',
  'publishing', 'published', 'rejected', 'failed'
);
create type job_kind   as enum ('research', 'script', 'script_qa', 'voice', 'render', 'video_qa', 'publish', 'track');
create type job_status as enum ('queued', 'running', 'done', 'failed');
create type decision   as enum ('approved', 'rejected', 'changes_requested');

-- ---------------------------------------------------------------- tables
create table settings (
  owner               uuid primary key default auth.uid(),
  monthly_budget_inr  numeric not null default 8000,
  usd_inr             numeric not null default 90,
  default_model       text    not null default 'claude-sonnet-5-5',
  check_model         text    not null default 'claude-haiku-5-5',
  updated_at          timestamptz not null default now()
);

create table channels (
  id               uuid primary key default gen_random_uuid(),
  owner            uuid not null default auth.uid(),
  slug             text not null unique,
  name             text not null,
  brand            brand_kind not null,
  platform         platform not null,
  made_for_kids    boolean not null default false,
  external_id      text,                       -- YouTube channel id / IG user id
  posts_per_week   jsonb not null default '{}', -- e.g. {"reel":3,"short":2}
  brand_guide      jsonb not null default '{}',
  created_at       timestamptz not null default now(),
  constraint baby_is_made_for_kids check (brand <> 'baby' or made_for_kids)
);

create table topics (
  id           uuid primary key default gen_random_uuid(),
  owner        uuid not null default auth.uid(),
  channel_id   uuid not null references channels(id) on delete cascade,
  title        text not null,
  angle        text,           -- what makes this video distinct
  series       text,
  evidence     text,           -- study / source to verify
  status       text not null default 'proposed'
               check (status in ('proposed', 'approved', 'rejected', 'used')),
  created_at   timestamptz not null default now()
);
create index topics_title_trgm on topics using gin (title gin_trgm_ops);

create table videos (
  id               uuid primary key default gen_random_uuid(),
  owner            uuid not null default auth.uid(),
  channel_id       uuid not null references channels(id) on delete cascade,
  topic_id         uuid references topics(id),
  format           video_format not null,
  title            text not null,
  description      text not null default '',
  tags             text[] not null default '{}',
  status           video_status not null default 'idea',
  current_version  int not null default 0,
  scheduled_at     timestamptz,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now()
);

create table video_versions (
  id              uuid primary key default gen_random_uuid(),
  video_id        uuid not null references videos(id) on delete cascade,
  version         int  not null,
  screenplay      jsonb,          -- scenes: visual / narration / sound / on_screen_text
  narration       text,           -- exactly what the voice reads
  video_path      text,           -- storage key or local master path
  preview_path    text,
  thumbnail_path  text,
  subtitles_srt   text,
  duration_s      numeric,
  width           int,
  height          int,
  qa_report       jsonb not null default '{}',
  qa_passed       boolean not null default false,
  created_at      timestamptz not null default now(),
  unique (video_id, version)
);

create table approvals (
  id          uuid primary key default gen_random_uuid(),
  video_id    uuid not null references videos(id) on delete cascade,
  version     int  not null,
  decision    decision not null,
  note        text,
  decided_by  uuid not null default auth.uid(),
  decided_at  timestamptz not null default now()
);

create table publications (
  id            uuid primary key default gen_random_uuid(),
  video_id      uuid not null references videos(id) on delete cascade,
  version       int  not null,
  platform      platform not null,
  external_id   text,
  url           text,
  privacy       text not null default 'private',
  status        text not null default 'pending'
                check (status in ('pending', 'uploaded', 'live', 'failed')),
  error         text,
  published_at  timestamptz,
  verified_at   timestamptz,
  created_at    timestamptz not null default now()
);

create table jobs (
  id            bigserial primary key,
  owner         uuid not null,
  video_id      uuid references videos(id) on delete cascade,
  kind          job_kind not null,
  status        job_status not null default 'queued',
  payload       jsonb not null default '{}',
  result        jsonb,
  attempts      int not null default 0,
  max_attempts  int not null default 3,
  run_after     timestamptz not null default now(),
  locked_by     text,
  locked_at     timestamptz,
  last_error    text,
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now()
);
create index jobs_ready on jobs (kind, run_after) where status = 'queued';

create table cost_events (
  id             bigserial primary key,
  owner          uuid not null,
  job_id         bigint references jobs(id) on delete set null,
  provider       text not null,
  model          text,
  input_tokens   int not null default 0,
  output_tokens  int not null default 0,
  units          numeric not null default 0,   -- e.g. TTS characters
  usd            numeric not null,
  created_at     timestamptz not null default now()
);

create table metrics (
  id             bigserial primary key,
  video_id       uuid not null references videos(id) on delete cascade,
  platform       platform not null,
  captured_on    date not null,
  views          bigint, watch_minutes numeric, avg_view_pct numeric, ctr numeric,
  subs_gained    int, reach bigint, saves int, shares int, likes int, comments int,
  unique (video_id, platform, captured_on)
);

create table channel_stats (
  channel_id   uuid not null references channels(id) on delete cascade,
  captured_on  date not null,
  followers    bigint, total_views bigint, est_revenue_usd numeric,
  primary key (channel_id, captured_on)
);

create table audit_log (
  id         bigserial primary key,
  at         timestamptz not null default now(),
  actor      uuid,
  action     text not null,
  video_id   uuid,
  detail     jsonb not null default '{}'
);

-- ---------------------------------------------------------------- helpers
create or replace function touch_updated_at() returns trigger language plpgsql as $$
begin new.updated_at := now(); return new; end $$;
create trigger videos_touch before update on videos for each row execute function touch_updated_at();
create trigger jobs_touch   before update on jobs   for each row execute function touch_updated_at();

-- Near-duplicate topic detection (trigram similarity, same channel).
create or replace function similar_topics(p_channel uuid, p_title text, p_threshold real default 0.45)
returns table (topic_id uuid, title text, score real) language sql stable as $$
  select t.id, t.title, similarity(t.title, p_title)
  from topics t
  where t.channel_id = p_channel and similarity(t.title, p_title) >= p_threshold
  order by 3 desc
$$;

-- ================================================================ APPROVAL GATE
-- True only when the newest human decision on this exact version is
-- 'approved' AND that version passed automated QA.
create or replace function has_approval(p_video uuid, p_version int) returns boolean
language sql stable as $$
  select coalesce((
    select a.decision = 'approved'
    from approvals a
    where a.video_id = p_video and a.version = p_version
    order by a.decided_at desc, a.id desc
    limit 1), false)
  and exists (select 1 from video_versions v
              where v.video_id = p_video and v.version = p_version and v.qa_passed)
$$;

-- Approvals can only be written by a signed-in human (auth.uid() set),
-- who owns the channel, for a QA-passed version that is awaiting approval.
-- The AI worker uses the service key, so auth.uid() is null and it is refused.
create or replace function guard_approval() returns trigger language plpgsql as $$
declare v videos%rowtype;
begin
  if tg_op <> 'INSERT' then
    raise exception 'approvals are append-only';
  end if;
  if auth.uid() is null then
    raise exception 'approval refused: only a signed-in human can approve';
  end if;
  select * into v from videos where id = new.video_id;
  if v.owner is distinct from auth.uid() then
    raise exception 'approval refused: not the owner of this video';
  end if;
  if new.version <> v.current_version then
    raise exception 'approval refused: version % is not the current version %', new.version, v.current_version;
  end if;
  if new.decision = 'approved' and not exists (
       select 1 from video_versions where video_id = new.video_id and version = new.version and qa_passed) then
    raise exception 'approval refused: version % has not passed QA', new.version;
  end if;
  if v.status not in ('awaiting_approval', 'approved', 'scheduled') then
    raise exception 'approval refused: video is %, not awaiting approval', v.status;
  end if;
  new.decided_by := auth.uid();
  new.decided_at := now();
  insert into audit_log(actor, action, video_id, detail)
    values (auth.uid(), 'decision:' || new.decision, new.video_id, jsonb_build_object('version', new.version, 'note', new.note));
  return new;
end $$;
create trigger approvals_guard before insert or update or delete on approvals
  for each row execute function guard_approval();

-- Videos cannot move into approved / scheduled / publishing / published
-- without an approval of the current version, and the version cannot be
-- swapped after approval.
create or replace function guard_video_status() returns trigger language plpgsql as $$
begin
  if tg_op = 'UPDATE' and new.current_version <> old.current_version
     and old.status in ('approved', 'scheduled', 'publishing', 'published') then
    raise exception 'publish gate: cannot change the version of an approved video; request changes first';
  end if;
  if new.status in ('approved', 'scheduled', 'publishing', 'published')
     and not has_approval(new.id, new.current_version) then
    raise exception 'publish gate: video % version % has no human approval', new.id, new.current_version;
  end if;
  return new;
end $$;
create trigger videos_gate before insert or update on videos
  for each row execute function guard_video_status();

-- Publish jobs cannot be queued, run or completed without approval.
create or replace function guard_publish_job() returns trigger language plpgsql as $$
declare ver int;
begin
  if new.kind = 'publish' then
    ver := (new.payload ->> 'version')::int;
    if ver is null or not has_approval(new.video_id, ver) then
      raise exception 'publish gate: publish job for video % has no approved version', new.video_id;
    end if;
  end if;
  return new;
end $$;
create trigger jobs_gate before insert or update on jobs
  for each row execute function guard_publish_job();

-- Publication rows (any upload, even private) require approval.
create or replace function guard_publication() returns trigger language plpgsql as $$
begin
  if not has_approval(new.video_id, new.version) then
    raise exception 'publish gate: no approval for video % version %', new.video_id, new.version;
  end if;
  return new;
end $$;
create trigger publications_gate before insert or update on publications
  for each row execute function guard_publication();

-- ================================================================ JOB QUEUE
create or replace function claim_job(p_worker text, p_kinds job_kind[])
returns setof jobs language sql as $$
  update jobs j set status = 'running', locked_by = p_worker, locked_at = now(), attempts = j.attempts + 1
  where j.id = (
    select id from jobs
    where status = 'queued' and run_after <= now() and kind = any(p_kinds)
    order by run_after, id
    for update skip locked
    limit 1)
  returning j.*
$$;

create or replace function complete_job(p_id bigint, p_result jsonb default '{}') returns void
language sql as $$
  update jobs set status = 'done', result = p_result, locked_by = null, locked_at = null where id = p_id
$$;

-- Exponential back-off: 1, 2, 4 … minutes; failed after max_attempts.
create or replace function fail_job(p_id bigint, p_error text) returns job_status
language plpgsql as $$
declare j jobs%rowtype;
begin
  select * into j from jobs where id = p_id for update;
  if j.attempts >= j.max_attempts then
    update jobs set status = 'failed', last_error = p_error, locked_by = null, locked_at = null where id = p_id;
    return 'failed';
  end if;
  update jobs set status = 'queued', last_error = p_error, locked_by = null, locked_at = null,
                  run_after = now() + make_interval(mins => power(2, j.attempts - 1)::int)
  where id = p_id;
  return 'queued';
end $$;

-- Recover jobs whose worker died mid-run.
create or replace function requeue_stale_jobs(p_older_than interval default interval '30 minutes')
returns int language sql as $$
  with r as (
    update jobs set status = 'queued', locked_by = null, locked_at = null,
                    last_error = coalesce(last_error, '') || ' [requeued after stale lock]'
    where status = 'running' and locked_at < now() - p_older_than
    returning 1)
  select count(*)::int from r
$$;

-- ================================================================ BUDGET
create or replace function month_spend_inr(p_owner uuid) returns numeric language sql stable as $$
  select coalesce(sum(c.usd), 0) * coalesce((select usd_inr from settings where owner = p_owner), 90)
  from cost_events c
  where c.owner = p_owner and c.created_at >= date_trunc('month', now())
$$;

create or replace function budget_left_inr(p_owner uuid) returns numeric language sql stable as $$
  select coalesce((select monthly_budget_inr from settings where owner = p_owner), 8000) - month_spend_inr(p_owner)
$$;

-- ================================================================ RLS
alter table settings       enable row level security;
alter table channels       enable row level security;
alter table topics         enable row level security;
alter table videos         enable row level security;
alter table video_versions enable row level security;
alter table approvals      enable row level security;
alter table publications   enable row level security;
alter table jobs           enable row level security;
alter table cost_events    enable row level security;
alter table metrics        enable row level security;
alter table audit_log      enable row level security;
alter table channel_stats  enable row level security;

create policy own_settings on settings for all using (owner = auth.uid()) with check (owner = auth.uid());
create policy own_channels on channels for all using (owner = auth.uid()) with check (owner = auth.uid());
create policy own_topics   on topics   for all using (owner = auth.uid()) with check (owner = auth.uid());
create policy own_videos   on videos   for all using (owner = auth.uid()) with check (owner = auth.uid());
create policy own_jobs     on jobs     for select using (owner = auth.uid());
create policy own_costs    on cost_events for select using (owner = auth.uid());
create policy own_versions on video_versions for select
  using (exists (select 1 from videos v where v.id = video_id and v.owner = auth.uid()));
create policy own_approvals_read on approvals for select
  using (exists (select 1 from videos v where v.id = video_id and v.owner = auth.uid()));
create policy own_approvals_write on approvals for insert
  with check (exists (select 1 from videos v where v.id = video_id and v.owner = auth.uid()));
create policy own_publications on publications for select
  using (exists (select 1 from videos v where v.id = video_id and v.owner = auth.uid()));
create policy own_metrics on metrics for select
  using (exists (select 1 from videos v where v.id = video_id and v.owner = auth.uid()));
create policy own_channel_stats on channel_stats for select
  using (exists (select 1 from channels c where c.id = channel_id and c.owner = auth.uid()));
create policy own_audit on audit_log for select using (actor = auth.uid()
  or exists (select 1 from videos v where v.id = video_id and v.owner = auth.uid()));

-- Signed-in users may request changes / re-render through jobs only for their own videos,
-- and never publish jobs directly (publish is queued by the approve_video function).
create policy own_jobs_insert on jobs for insert
  with check (owner = auth.uid() and kind <> 'publish');

-- ================================================================ HUMAN ACTIONS
-- One call from the dashboard: records the decision and moves the video on.
create or replace function decide_video(p_video uuid, p_decision decision, p_note text default null,
                                        p_publish_at timestamptz default null)
returns video_status language plpgsql security definer set search_path = public as $$
declare v videos%rowtype; ch channels%rowtype; next_status video_status;
begin
  select * into v from videos where id = p_video for update;
  if v.id is null or v.owner is distinct from auth.uid() then
    raise exception 'not found or not yours';
  end if;
  insert into approvals(video_id, version, decision, note) values (p_video, v.current_version, p_decision, p_note);
  if p_decision = 'approved' then
    next_status := case when p_publish_at is null then 'approved' else 'scheduled' end;
    update videos set status = next_status, scheduled_at = p_publish_at where id = p_video;
    select * into ch from channels where id = v.channel_id;
    insert into jobs(owner, video_id, kind, payload, run_after)
      values (v.owner, p_video, 'publish',
              jsonb_build_object('version', v.current_version, 'platform', ch.platform),
              coalesce(p_publish_at, now()));
  elsif p_decision = 'changes_requested' then
    next_status := 'changes_requested';
    update videos set status = next_status where id = p_video;
    insert into jobs(owner, video_id, kind, payload)
      values (v.owner, p_video, 'script', jsonb_build_object('revise_from', v.current_version, 'note', p_note));
  else
    next_status := 'rejected';
    update videos set status = next_status where id = p_video;
  end if;
  return next_status;
end $$;

revoke all on function decide_video(uuid, decision, text, timestamptz) from public;
grant execute on function decide_video(uuid, decision, text, timestamptz) to authenticated;

-- Queue and budget functions are for the server-side worker only.
revoke all on function claim_job(text, job_kind[]), complete_job(bigint, jsonb), fail_job(bigint, text),
  requeue_stale_jobs(interval), month_spend_inr(uuid), budget_left_inr(uuid) from public, anon, authenticated;
