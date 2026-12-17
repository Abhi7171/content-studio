# Setup

About 45 minutes. Steps marked **(you)** need your accounts; the rest Claude can do once Supabase, Railway and GitHub are connected.

## 1. Accounts (you)
1. Create the YouTube channels **Why We Do** and **Pebble Patch** (check the names are free). In YouTube Studio → Settings → Channel → Advanced, set Pebble Patch to *Made for kids*.
2. Create the Instagram account, switch it to a **Professional** account, and link it to a Facebook Page.
3. Buy at least US$5 of Claude API credit at platform.claude.com → Billing, and create an API key. (Your Claude chat plan does not cover API calls.)

## 2. Database
1. Create a Supabase project (free plan, region Mumbai `ap-south-1`).
2. Run `supabase/migrations/0001_init.sql`, then `0002_storage.sql` in the SQL editor.
3. Authentication → Users → **Invite** your email. Sign-ups are disabled in the app; only invited users can sign in.
4. Sign in to the dashboard once, then edit the email in `supabase/seed.sql` and run it, then run `seed_topics.sql`.

## 3. Railway
Two services from this repo:

| Service | Root | Start | Variables |
| --- | --- | --- | --- |
| dashboard | `dashboard` | `npm run build` / `npm start` | `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` |
| worker | `worker` | Dockerfile | `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `ANTHROPIC_API_KEY` |

Set Railway's usage limit (Workspace → Usage) to your budget so it can never bill more.

## 4. Your PC (render + publish agent)
```
cd worker
py -m pip install -r requirements.txt
copy .env.example .env   # fill in DATABASE_URL, SUPABASE_*, REELFACTORY_ROOT, YouTube + Instagram
py -m studio.main pc
```
Import your existing reel into the approval queue:
```
py -m studio.main import-reel whywedo-ig "C:\Users\monic\ReelFactory\reels\why-we-overthink"
```

## 5. YouTube API (you + Claude)
1. Google Cloud console → new project → enable **YouTube Data API v3** → OAuth consent screen (External, add yourself as test user) → OAuth client (Desktop).
2. Run the one-time consent flow to get a refresh token (Claude can walk you through it) and put the three values in the PC agent's `.env`.
3. Until you pass YouTube's API compliance audit, uploads arrive **private**; you click Publish in YouTube Studio. File the audit form once the channel is running.

## 6. Instagram API (you + Claude)
1. developers.facebook.com → create an app → add *Instagram* (Instagram API with Facebook Login) → permissions `instagram_content_publish`, `pages_read_engagement`.
2. Generate a long-lived user token and your IG user ID; put them in the PC agent's `.env` as `IG_ACCESS_TOKEN`, `IG_USER_ID`.

## Rendering new videos
The `render` job writes a brief to `ReelFactory/inbox/<slug>/` (script, voice text with spoken forms, per-scene picture notes, sourced facts). ReelFactory renders it in a Claude session on your PC, into `ReelFactory/reels/<slug>/`. The agent notices the finished file within 10 minutes, runs video QA and puts it in your approval queue.
