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
