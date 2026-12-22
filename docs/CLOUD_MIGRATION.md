# Creator Studio cloud migration

Creator Studio source is versioned in GitHub at `samudralasrikanth/algo-trader`.
The Mac checkout is a development copy only. Generated videos, local runtime state,
voice files, credentials, and temporary footage stay out of Git and belong in cloud
object storage after the worker is deployed.

Netlify hosts the dashboard and lightweight functions. A separate persistent worker
must run FFmpeg, narration, captioning, scheduling, retries, and publishing. The
worker needs a managed database and object storage. ChatGPT Space is the private
project hub for requirements, handoffs, and reviews; it is not the rendering worker.

- Never commit `.env`, OAuth tokens, `social.json`, runtime state, or generated media.
- Keep destination IDs, approvals, costs, and job states in the managed database.
- Keep MP4, WAV, SRT, posters, and source manifests in object storage.
- Deploy only from the reviewed Git branch, never from the dirty Mac checkout.
- Verify one complete render with the Mac offline before enabling unattended schedules.

The repository contains unrelated Nexora edits and a large local media tree. Creator
Studio must be staged separately and reviewed before pushing.
