# Content Studio

One system for three accounts: **Why We Do** (YouTube + Instagram, psychology) and **Pebble Patch** (YouTube, made for kids).
AI prepares everything; **nothing publishes until you approve it**, and that rule is enforced inside the database.

```
supabase/migrations/   schema, approval gate, job queue, budget, row-level security
supabase/seed*.sql     your 3 channels and the first 90 ideas
worker/studio/         Python: research, screenplays, QA, ReelFactory bridge, publishers
worker/tests/          37 tests (real Postgres, your real reel, full pipeline run)
dashboard/             Next.js 16 + Tailwind: overview, approvals, ideas, studio, channels, analytics, settings
docs/SETUP.md          step-by-step setup
```

## How a video moves

`idea → research → script → script QA (auto-rewrite up to 2×) → render (ReelFactory on your PC) → video QA → awaiting approval → you approve → publish → track`

| Runs where | Job kinds |
| --- | --- |
| Railway worker (`python -m studio.main cloud`) | research, script, script_qa, track |
| Your PC (`python -m studio.main pc`) | render hand-off, video_qa, publish |

## The approval gate

* `approvals` rows can only be written by a signed-in human (`auth.uid()` set) who owns the video, for the current version, after it passed QA. The worker uses the service key, so it cannot approve.
* Videos cannot enter `approved / scheduled / publishing / published`, publish jobs cannot be queued or run, and `publications` rows cannot exist without that approval.
* Approvals are append-only. A rejection after an approval blocks the pending publish job.
* A new version after approval needs a new approval.

## Narration safety

Screenplays keep `visual`, `sound`, `on_screen_text` and `notes` separate from `narration`. Before voice-over, every narration line is checked for scene numbers, labels (`VISUAL DIRECTION:`, `NARRATION:`), screenplay terms (`CUT TO`), camera directions, character labels, bracketed notes, markdown, URLs and emoji. Numbers use `{display|spoken}` (e.g. `{2016|twenty sixteen}`) so subtitles show "2016" and the voice says it correctly.

## Tests

```
cd worker && pip install -r requirements.txt && pytest -q
```
Needs a local Postgres (see `tests/conftest.py` for the DSN) and ffmpeg.
