# Creator Studio architecture

## Current deployable increment

The static dashboard is `web_app/creator-studio/` and is deployed by Netlify using
`netlify.toml`. The local worker is `nexus_video/local_studio/server.py`. It owns a
single durable local queue, daily scheduler, narration/caption preparation, action
footage import, FFmpeg assembly, verification, approval, and publication adapters.

State remains stored as private JSON under `web_app/creator-studio/.runtime/` as
the local worker ledger and compatibility fallback. When persistence is enabled,
the active `creator-studio` Supabase project has isolated
`creator_*` tables with RLS for owners, series, destinations, projects, versions,
assets, jobs, approvals, worker runs, and worker tokens. Set
`CREATOR_STUDIO_PERSISTENCE=1` and `CREATOR_OWNER_ID` in the Mac worker environment
to mirror structured records. This increment does not move media. Output sidecars
and MP4s remain under the ignored generated directory and are `mac_only`.

The local server binds to `127.0.0.1` and bootstraps an HttpOnly owner cookie for
the local dashboard. API reads and mutations require that cookie or the owner token
header. The hosted operations page receives a sanitized status snapshot through the
Netlify function `netlify/functions/creator_status.mjs`.

## Current cloud boundary and deferred media boundary

GitHub is the source of truth. Netlify hosts the dashboard and lightweight HTTP
functions. A managed database will store projects, series, destinations, jobs,
approvals, costs, and performance snapshots. Private object storage will hold MP4,
WAV, SRT, posters, scene files, and source manifests. The Mac remains the rendering
worker for the current zero-hosting-cost setup; a cloud worker can replace it later.

## Security boundary

Credentials stay in local runtime files or provider secret stores and never enter
browser storage, Git, status snapshots, or logs. Local mutation endpoints are
loopback/origin restricted and require the owner cookie/token. Supabase RLS limits
browser data to an active `creator_owners` row; the Mac worker uses a private
service key and scoped worker identity. Hosted status remains sanitized and must
be connected to owner auth before private production data is enabled.

## State flow

`research → idea → script → scenes → narration/captions → moving footage → render →
verify → review approval → scheduled release → upload → processing → verified link`

Every transition must retain timestamps, inputs, outputs, errors, rights metadata,
and an estimated or actual cost. An ambiguous upload is reconciled before retrying.

## Daily channel generation increment

`nexus_video/local_studio/generation.py` adds an independent daily job queue with
one platform account per channel series. It reserves estimated costs before paid
work and snapshots each channel's niche, script and destination. No cross-posting
is performed. `generation_providers.py` supplies persisted Runway image, motion and
speech tasks plus optional OpenRouter fictional drafting. The existing action-video
renderer now accepts an injected narrator and records its real provider identity.

The loopback API is `/api/studio/generation` with config, queue and resume POST
routes. The UI is `/creator-studio/generation/`, linked from the operations page.
The local JSON queue is a worker projection; every generation event is mirrored
through `CreatorPersistence` into the existing shared series/destination/project/
asset/job/approval tables when enabled. Existing legacy publication adapters
remain separate. The generator stops at one account-specific unapproved release.
Media records explicitly use `mac_only` until object storage is configured. See
`docs/DAILY_GENERATION.md` for provider setup, budget assumptions, recovery and
deployment limits.
