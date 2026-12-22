# Creator Studio handoff

## Current objective

Operate the private Creator Studio with the Mac as the zero-hosting-cost worker,
while keeping source code in GitHub and the dashboard on Netlify.

## Completed

- Existing dashboard, local worker, queue, scheduler, captions, action-footage
  import, FFmpeg render, source manifests, approvals, and publication adapters were
  inspected and retained.
- Creator Studio migration branch pushed to GitHub:
  `codex/creator-studio-cloud-migration`.
- Cloud migration guide added at `docs/CLOUD_MIGRATION.md`.
- Durable project instructions added in `AGENTS.md`, `ARCHITECTURE.md`,
  `docs/PRODUCT_REQUIREMENTS.md`, and `docs/OPERATIONS.md`.
- macOS worker installer fixed to use `/usr/bin/python3` rather than Xcode's
  embedded interpreter.
- Creator Studio test suite passes 11/11 tests.
- Applied the isolated `creator_*` schema to the active `creator-studio` Supabase
  project with row-level security enabled on every table.
- Added a server-side persistence adapter with a scoped Mac worker identity and
  private worker token files. It is opt-in until `CREATOR_OWNER_ID` is configured.
- Local API reads and mutations now require a loopback owner cookie or owner token.
- Approval records include a material version hash and are invalidated by action
  footage edits.

## Verified locally

`GET http://127.0.0.1:8000/api/studio/pipeline` returned a live sanitized pipeline
snapshot while the worker was running after local authentication bootstrap. The
Creator Studio test suite now passes 14/14 tests.
An unauthenticated API request returned `401`; loading the local dashboard first
set the owner cookie and the same request returned `200`. The worker is currently
running manually on port 8000.

## Known limitations

- The Mac must be awake for unattended generation.
- Hosted status is a sanitized monitor; private owner authentication for hosted
  production operations still needs to be wired to the existing owner auth choice.
- Social API credentials and publication permissions have not been live-verified in
  this session.
- The current queue may wait for imported action footage; it does not invent a
  matching moving shot from unrelated images.
- Generated MP4s and runtime state remain local until object storage is configured.
- The Supabase project currently has no owner row because no authenticated user
  exists in that project yet. The owner must sign in once and the resulting UUID
  must be added to `creator_owners` and `CREATOR_OWNER_ID` before remote mirroring
  is enabled.
- The launchd service remains installed but this macOS session's launchd sandbox
  denies imports from the workspace. Use `npm run studio` manually for now; this
  is an environment limitation, not a change to the renderer or queue.

## Next implementation step

Create the owner account in the `creator-studio` Supabase project, insert its owner
row, set `CREATOR_STUDIO_PERSISTENCE=1`, and run an explicit local import of the
existing JSON records. Keep a dated local backup and keep the Mac worker as the
renderer during migration.

## Daily channel generation increment

The new local generation workspace is available at `/creator-studio/generation/`.
Each configured series owns exactly one platform account, its own script backlog,
schedule, narration choice, budget reservation, production job, and review-only
release. The generator does not cross-post or reuse prepared narration across
channels. Existing legacy queues and publication adapters remain separate.

Run `python3 -m unittest discover -s tests -p 'test_creator*.py' -v` to execute the
36 Creator Studio tests. The suite passed with one expected skip because the local
FFmpeg Flite fixture is unavailable in this environment. JavaScript syntax checks
also pass. Tests cover channel isolation, schedule claims, restart recovery,
budgets, paid-off mode, unknown provider-task reconciliation, API access control,
and the existing rendering pipeline.

Paid generation and scheduling default to disabled. Runway and OpenRouter keys,
actual destination account IDs, provider terms, and live publication permissions
remain operator configuration. The new queue stops at `awaiting_review`; it does
not upload or publish. See `docs/DAILY_GENERATION.md` for cost assumptions and
recovery behavior.
