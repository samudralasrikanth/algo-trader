# Daily channel video generation

Each platform account has an independent channel series, niche, schedule, script,
production job and MP4. A job has exactly one destination. The generator does not
cross-post or reuse the same prepared narration for another channel.

## Run and configure

Run `npm run studio` on the existing worker. Open
`http://localhost:8000/creator-studio/generation/`.

Add a channel using its actual platform account ID. Account records are settings,
not proof of an OAuth connection or publication permission. Repeat for every
YouTube channel, Instagram professional account and Facebook Page, even if two
accounts cover related niches.

Set the niche, brief, style, time zone and generation time. The initial preset is
three 10-second scenes and an English narrator. Each narration line must fit
within its scene. Choose an original script backlog, or fresh fictional drafting.
Backlogs are consumed without cycling back to old scripts. Factual backlogs need
source links. AI drafting currently supports fiction only, not autonomous factual
research. An editorial review is still required.

The example in `nexus_video/local_studio/generation.example.json` is disabled and
contains a placeholder account ID. It must be replaced before use. The UI can
insert a sample fiction script or copy a writing prompt to use in ChatGPT.

## Providers

Set `RUNWAYML_API_SECRET` in the worker environment. It is used for Gen-4 Image
720p keyframes followed by 10-second Gen-4 Turbo image-to-video clips. The worker
records task IDs before polling. It downloads moving footage and retains source
and rights details. It never substitutes arbitrary stock clips for missing action.

Choose the installed local Mithi narrator to preserve existing narration behavior,
or Runway's Eleven Multilingual v2 with a named Runway voice preset, initially Maya.
Set `OPENROUTER_API_KEY` only for fresh fictional drafting. The optional
`STUDIO_DRAFT_MODEL` defaults to the existing project's low-cost model family.
Prepared backlogs do not call the script API. ChatGPT Plus does not fund these APIs.

Verify current provider pricing, model availability, preset names and commercial
terms for the account before enabling paid generation. These integrations were
implemented from official API documentation but have not been called with live
credentials in this increment. Provider failures produce a held job, not a fake
successful output.

## Spending controls

Both the scheduler and paid generation are disabled in a new runtime. Enable each
channel separately. Enabling paid generation in the budget form authorizes
submission within the configured estimates.

Costs are integer paise. Reservations are serialized before any paid operation to
prevent concurrent jobs allocating the same budget. The default allowance is ₹1
per Runway credit, editable to include the actual exchange rate, taxes and fees.
Gen-4 Image is estimated at five credits per 720p image and Gen-4 Turbo at five
credits per second. The preset's three keyframes and 30 seconds of motion reserve
165 credits. Optional speech reserves another 27 credits. Fresh script drafting
adds a ₹10 allowance, with bounded input and output sizes.

At the default allowance the reservation is ₹165 with local narration, ₹192 with
Runway narration, or ₹202 including fresh fiction and Runway narration. The
initial ₹200 per-original limit deliberately holds the last combination until the
owner reviews the estimate and changes the limit or uses a prepared script.
A ₹2,000 monthly ceiling covers roughly ten Runway-narrated originals across all
channels before additional costs. It does not fund daily cinematic output for
many separate accounts.

These are conservative estimates, not verified invoices or guaranteed provider
billing caps. Provider charges can change. Hosting, local compute, storage and
third-party taxes/fees are outside the model unless included in the allowance.
Review the provider dashboard. No subscription, credit purchase or automatic
top-up was enabled by this change.

Failed or ambiguous requests retain their reservations. The UI shows both the
reservation and estimated submitted operations; neither is labeled actual spend.
There is no automatic refund or automatic provider-invoice reconciliation.
No additional paid operation can be submitted for an older budget month's job.

## Review and recovery

Open an original to play the MP4 and download narration, script, captions, source
manifest and the account-specific release record. Every release is
`awaiting_review` with no approval. The generation module does not upload or
publish. Legacy publication adapters are unchanged and have not been verified for
multiple accounts. Do not route a new channel through a legacy global credential
without first implementing and verifying correct account mapping.

If a worker restarts, active jobs become interrupted. Resume reuses saved provider
task IDs and downloaded outputs. Task creation is never automatically retried.
If submission returned no task ID, inspect the provider dashboard before replacing
the job; an unknown task may already have incurred charges. Polling failures can
be resumed. Completed voice and footage can be reused. There are at most five
manual attempts per job. A pause prevents further provider submissions at the next
checkpoint; already submitted tasks can still run or incur charges at the provider.

Only today's generation slot is claimed, once per channel. Missed dates are not
bulk-generated. A manual Generate today's short action bypasses the time of day,
but respects the start date, channel pause, global pause, budget and one-slot rule.

## Runtime and access

The service uses the existing loopback-only server and one generation worker.
Private state is saved atomically with mode 0600 in the ignored
`web_app/creator-studio/.runtime/generation.json`. When
`CREATOR_STUDIO_PERSISTENCE=1` and an owner is configured, each event is mirrored
to the existing Supabase `creator_*` records and the existing lease
claim/heartbeat methods are used. Without those values the same file is an
explicit local fallback. Media remains in the ignored `generated/` directory and
is labelled `mac_only` in the shared asset record. The server reserves its port
before loading state to avoid concurrent local server ownership.

The Mac must be awake and connected for rendering. Object storage, cloud rendering
and hosted generation controls are not implemented by this increment. The hosted
generation page disables its controls and explains that a local worker is required.
Existing public status sync does not receive private scripts or account
configuration.

## Verification

Run `python3 -m unittest discover -s tests -p 'test_creator*.py' -v`.
The suite covers distinct channel outputs, exact narration duplicate prevention,
slot claiming, restart behavior, budgets, paid-off mode, task reconciliation and
loopback API access. A real FFmpeg test produces and decodes 30 seconds of vertical
video with a portable generated audio tone and timed captions. Its footage is an
obvious synthetic test pattern. It proves media assembly, not speech quality, live
AI quality or publication. It is technical test media, not a production example.

Official API references used in implementation

- https://docs.dev.runwayml.com/api/
- https://docs.dev.runwayml.com/api-details/sdks/
- https://docs.dev.runwayml.com/assets/inputs/
- https://docs.dev.runwayml.com/guides/pricing/
- https://docs.dev.runwayml.com/characters/custom-voice/
