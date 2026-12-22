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

## Verified locally

`GET http://127.0.0.1:8000/api/studio/pipeline` returned a live sanitized pipeline
snapshot while the worker was running.

## Known limitations

- The Mac must be awake for unattended generation.
- Hosted status is a sanitized monitor; private owner authentication for hosted
  production operations still needs to be wired to the existing owner auth choice.
- Social API credentials and publication permissions have not been live-verified in
  this session.
- The current queue may wait for imported action footage; it does not invent a
  matching moving shot from unrelated images.
- Generated MP4s and runtime state remain local until object storage is configured.

## Next implementation step

Add persistent owner-authenticated storage for series, destinations, jobs,
approvals, assets, costs, and performance snapshots, then migrate the local JSON
state with a verified backup. Keep the Mac worker as the renderer during migration.
