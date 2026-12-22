# Creator Studio operations

## Start the Mac worker

```bash
npm run studio
```

For login startup on macOS:

```bash
python3 scripts/install_creator_worker.py
```

The Mac must be awake, connected to the internet, and logged in. Closing the
browser does not stop the worker. Sleeping or shutting down the Mac pauses local
production.

If macOS launchd reports an import or workspace-permission error, run `npm run
studio` manually. The worker and queue are unchanged; the restriction is specific
to the current managed macOS session.

## Persistent database mode

The active `creator-studio` Supabase project now contains the isolated Creator
Studio schema. To enable structured mirroring on the Mac, add these values to the
ignored root `.env` or launch-service environment:

```text
CREATOR_STUDIO_PERSISTENCE=1
CREATOR_OWNER_ID=<authenticated owner's Supabase user UUID>
SUPABASE_URL=<project URL>
SUPABASE_SERVICE_ROLE_KEY=<server-side key only>
```

The service key never belongs in browser code or Git. If persistence is disabled
or unavailable, the worker uses its private local JSON ledger and reports
`local-fallback`; it does not claim cross-device project data.

This increment does not upload MP4, WAV, SRT, or source media. Those assets remain
explicitly `mac_only` until private object storage and signed browser downloads are
implemented.

Owner versus worker credentials:

- Owner: `CREATOR_OWNER_ID` identifies the Supabase Auth user. The local browser
  uses the HttpOnly `creator_owner` cookie; `CREATOR_STUDIO_OWNER_TOKEN` may be
  supplied for local API automation. If omitted, the server creates
  `.runtime/owner-token` with mode 0600.
- Worker: `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, and
  `CREATOR_STUDIO_PERSISTENCE=1` enable the Mac worker mirror. The worker identity
  is generated in `.runtime/worker-id` and `.runtime/worker-token`, registered as
  a scoped `creator_worker_tokens` record, and is not an environment variable.
  Never copy either file into Git or browser storage.

## Import existing local records

Use the explicit importer from the repository root. It validates the local ledger
and creates a dated backup without sending anything:

```bash
python3 scripts/import_creator_state.py
```

After setting the owner and persistence environment variables, run the remote
mirror deliberately:

```bash
python3 scripts/import_creator_state.py --apply
```

The importer touches only `pipeline.json` records. It never reads `.env` values for
upload, never uploads generated media, and aborts before remote writes if validation
or owner configuration fails.

## Daily path

The worker refreshes the dated research/plan inputs, claims each due slot once,
prepares narration and captions, waits for matching moving footage, renders and
verifies the MP4, then leaves it awaiting human review unless an explicitly
authorized destination is configured.

## Operator checks

1. Open the local operations page and inspect exceptions first.
2. Confirm the topic, script, shot actions, voice, and rights records.
3. Import or select footage that visibly performs the narrated action.
4. Review the complete MP4, captions, audio, and source manifest.
5. Approve the exact version and destinations, or record a manual publication link.
6. Review failed jobs and costs before enabling the next slot.

## Recovery

Interrupted jobs are persisted and marked for review. Reconcile ambiguous platform
uploads before retrying. Retry only the affected destination. Pause the schedule
when footage, budget, credentials, or rights are unavailable.

## Daily videos for separate platform channels

Use `/creator-studio/generation/` on the local worker. Configure one independent
series for every platform account. Add the actual account ID and an original
script backlog or an original-fiction brief. These jobs do not cross-post.
Read `docs/DAILY_GENERATION.md` before authorizing paid generation. It documents
worker environment variables, the three-scene preset, cost reservations, pauses,
recovery and why live production still requires the Mac to remain awake.
