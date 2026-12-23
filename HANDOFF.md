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
- Creator Studio test suite passes all 38 tests. The FFmpeg assembly test now
  uses a portable generated audio tone instead of the unavailable Flite filter.
- Applied the isolated `creator_*` schema to the active `creator-studio` Supabase
  project with row-level security enabled on every table.
- Added a server-side persistence adapter with a scoped Mac worker identity and
  private worker token files. It is opt-in until `CREATOR_OWNER_ID` is configured.
- Local API reads and mutations now require a loopback owner cookie or owner token.
- Approval records include a material version hash and are invalidated by action
  footage edits.
- The daily channel generator mirrors each account-specific series, destination,
  project/version, asset, job, approval and worker event into the existing
  `creator_*` schema. It reuses the existing claim/heartbeat lease adapter and
  does not create a second remote queue.

## Verified locally

The running local worker returned a sanitized pipeline snapshot. For generation,
an unauthenticated request returned `401`, and the owner-cookie request returned
`200`. The generation page and its JavaScript and CSS assets returned `200`. The
combined Creator Studio suite passes 38/38 tests with no skips, including a
decoded 30-second FFmpeg export with audio and captions.

## Known limitations

- The Mac must be awake for unattended generation.
- Hosted status is a sanitized monitor; generation controls remain on the
  authenticated Mac worker until hosted owner-authenticated operations are
  deployed.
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

## Required setup before remote mirroring

Create the owner account in the `creator-studio` Supabase project, insert its owner
row, set `CREATOR_STUDIO_PERSISTENCE=1`, and run an explicit local import of the
existing JSON records. Keep a dated local backup and keep the Mac worker as the
renderer during migration.

## Daily channel generation increment

The generation workspace is available at `/creator-studio/generation/` on the
local worker. The UI/API uses the existing owner authentication.
Each configured series owns exactly one platform account, its own script backlog,
schedule, narration choice, budget reservation, production job, and review-only
release. The generator does not cross-post or reuse prepared narration across
channels. Existing legacy queues and publication adapters remain separate.

Run `python3 -m unittest discover -s tests -p 'test_creator*.py' -v` to execute the
38 Creator Studio tests. The suite passed without skips. JavaScript syntax checks
also pass. Tests cover channel isolation, schedule claims, restart recovery,
budgets, paid-off mode, unknown provider-task reconciliation, API access control,
and the existing rendering pipeline.

Paid generation and scheduling default to disabled. Runway and OpenRouter keys,
actual destination account IDs, provider terms, and live publication permissions
remain operator configuration. The new queue stops at `awaiting_review`; it does
not upload or publish. See `docs/DAILY_GENERATION.md` for cost assumptions and
recovery behavior.

Worker credentials are generated as mode-0600 files at the runtime path
(`worker-id` and `worker-token`) and are registered against the owner when
Supabase mirroring is enabled. They are not environment variables and are never
committed. The browser owner credential is the existing `CREATOR_STUDIO_OWNER_TOKEN`
(or the generated mode-0600 `owner-token` file); `CREATOR_OWNER_ID` is the
Supabase Auth UUID, not a secret.

## Real channel production verification (pending provider and account setup)

The live generation ledger has no configured series or jobs. The social connection
ledger has no verified accounts. Existing branding records identify YouTube Smart
Living Studio (`UC2hh-hkZtiHuuoc1NPo6e2w`) for practical home tips and Facebook
Smart Living Crafts (`61597978854009`) for quick crafts. Instagram Smart Living
Style is identified by `smartlivingstyleus` and its fashion niche, but its
professional account ID is absent. These branding records are historical account
details, not a fresh OAuth verification. Do not substitute the handle for an ID.

The Mac has local Mithi voice and FFmpeg. `RUNWAYML_API_SECRET` and
`CREATOR_OWNER_ID` are absent; `CREATOR_STUDIO_PERSISTENCE` is disabled. No new
paid provider tasks were submitted and no Supabase import was applied. The
repository contains three earlier original pilot outputs with distinct scripts,
niches and licensed or generated moving footage. Their MP4s were decoded in this
verification, but they predate this run and are not evidence of a new live provider
job or remote persistence.

- YouTube Smart Living Studio: `3 small kitchen reset moves you can try today`,
  46 seconds, 720×1280, local Mithi Charvi voice. Existing MP4:
  `web_app/creator-studio/generated/pilot-youtube/video.mp4`.
- Instagram Smart Living Style: `Two easy ways to style a white top`, 32 seconds,
  720×1280, local Mithi Charvi voice. Existing MP4:
  `web_app/creator-studio/generated/pilot-instagram/video.mp4`.
- Facebook Smart Living Crafts: `Fold a paper airplane from one sheet`,
  33.5 seconds, 720×1280, local Mithi Satvik voice. Existing MP4:
  `web_app/creator-studio/generated/pilot-facebook/video.mp4`.

All three have audio, source manifests and caption sidecars and decoded without an
FFmpeg error. Visual spot checks found action footage aligned to the topic in the
sampled frames. Their videos have now been re-rendered without title bars or
burned-in captions; the timed `.srt` captions remain separate. The Facebook film
still uses a close crop with empty letterbox areas. Voice files and narration
identity are recorded, but voice quality was not independently listened to here.
Full narrative, caption timing and continuity still need owner review. Manifests
record `serviceCostUSD: 0`; paid provider invoices were not independently verified.

At the current configured allowance, each new 30-second three-scene video would
reserve 165 Runway credits at ₹1 per credit (₹165) with local Mithi narration.
Three distinct originals would reserve ₹495 before taxes or provider price
changes. This is a code estimate, not a verified provider invoice. The paid switch
stays off until the owner authorizes a concrete run and supplies the Runway key.
Production stops at `awaiting_review`; publishing is a later milestone.

The explicit import dry run validated 9 existing pipeline jobs and made a backup
at `.runtime/import-backups/20261222T184243Z/pipeline.json`. The full suite passed
38/38, including a decoded 30-second, 720×1280 MP4 with audio and captions made
from technical test patterns. That fixture does not establish real narration or
visual quality. No new film has been assessed for character continuity, action
correspondence, voice quality, or visible defects. The next milestone is to
configure the real generation channels and review their new outputs. Once those
checks pass, add private object storage and authenticated hosted previews.
