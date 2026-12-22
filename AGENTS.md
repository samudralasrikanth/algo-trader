# Creator Studio project instructions

## Scope

Creator Studio is a private, owner-operated video production workspace. Preserve
the existing trading application and unrelated Nexora changes when modifying this
repository.

## Working rules

- Inspect existing behavior before changing it.
- Keep generated media, runtime state, OAuth tokens, API keys, and local databases
  out of Git.
- Prefer deterministic code for queues, schedules, state transitions, retries,
  approvals, and accounting. Use AI only for creative drafting and analysis.
- Do not claim that a social integration, publication, metric, revenue, or provider
  permission is verified without a real authorized check.
- All fictional stories must be labeled as fiction and factual claims must retain
  source links.
- A video is not ready until its MP4, audio, captions, visual timing, and source
  manifest have been checked.
- Keep new connections in review mode. Approval applies to the exact video version,
  metadata, destinations, and schedule.

## Local worker

Run `npm run studio` from the repository root. The Mac must remain awake and online.
The login service installer is `scripts/install_creator_worker.py`. Generated files
belong under the ignored runtime/output directories.

## Verification

Run `python3 -m unittest discover -s tests -p test_creator_studio.py -v` after
Creator Studio changes. Report blockers and unverified external integrations in
`HANDOFF.md`.
