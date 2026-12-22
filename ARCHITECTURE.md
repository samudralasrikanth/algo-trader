# Creator Studio architecture

## Current deployable increment

The static dashboard is `web_app/creator-studio/` and is deployed by Netlify using
`netlify.toml`. The local worker is `nexus_video/local_studio/server.py`. It owns a
single durable local queue, daily scheduler, narration/caption preparation, action
footage import, FFmpeg assembly, verification, approval, and publication adapters.

State is currently stored as private JSON under
`web_app/creator-studio/.runtime/`. Output sidecars and MP4 files are stored under
the ignored generated directory. The local server binds to `127.0.0.1`; the hosted
operations page receives a sanitized status snapshot through the Netlify function
`netlify/functions/creator_status.mjs`.

## Planned cloud boundary

GitHub is the source of truth. Netlify hosts the dashboard and lightweight HTTP
functions. A managed database will store projects, series, destinations, jobs,
approvals, costs, and performance snapshots. Private object storage will hold MP4,
WAV, SRT, posters, scene files, and source manifests. The Mac remains the rendering
worker for the current zero-hosting-cost setup; a cloud worker can replace it later.

## Security boundary

Credentials stay in local runtime files or provider secret stores and never enter
browser storage, Git, status snapshots, or logs. Local mutation endpoints are
loopback/origin restricted. Hosted status must remain sanitized and should be
owner-authenticated before private production data is enabled.

## State flow

`research → idea → script → scenes → narration/captions → moving footage → render →
verify → review approval → scheduled release → upload → processing → verified link`

Every transition must retain timestamps, inputs, outputs, errors, rights metadata,
and an estimated or actual cost. An ambiguous upload is reconciled before retrying.
