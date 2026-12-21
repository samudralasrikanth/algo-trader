# Smart Living Studio

Run from the repository root, then open [Creator Studio](http://localhost:8000/creator-studio/).

```bash
npm run studio
```

This starts the local Python web server, rendering queue and daily scheduler. Python 3.9 or newer, Pillow, FFmpeg and ffprobe are required. Install Pillow with `python3 -m pip install Pillow` if needed. The server binds to loopback and serves the existing NEXUS site too. A plain `python3 -m http.server` serves the layout but cannot generate videos. A static hosting deployment also needs this backend to render.

## Generate a video

1. Open **Generate videos** and choose a topic. Edit the English script if needed.
2. For a new topic, expand **Start with a new topic**, enter its title and select a template. **Draft script** creates an editable local editorial draft. This uses templates and performs no external research.
3. Optionally upload footage or an image you own or have permission to use. You can also upload a matching voice recording. Each upload must be under 50 MB. Footage loops if shorter than the narration, and its original audio is discarded.
4. Click **Generate video**. The server creates fresh speech, measures each sentence, renders the MP4 and verifies the export. Progress and errors appear beside the form.
5. Watch the result in the page. Download its MP4, script, captions, narration and source manifest. Completed and failed jobs appear in **Generation history**. A failed job has a **Retry** button.

The default export uses original procedural 3D scenes with moving objects and hands, English female narration and burned captions. Actions follow the measured spoken sentence boundaries. The seven original scripts have matching scenes. Edited scripts need matching uploaded footage, a new action scene, or an explicitly selected concept draft. Uploaded footage replaces the 3D scene. Concept draft mode uses the saved AI artwork with camera movement. The 3D style is illustrative. Photorealistic film footage and character lip sync are outside this local renderer. Review caption timing, pronunciation, the script and visual suitability before publishing. Sentence boundaries are measured from separately synthesized clips. Phrase timings within each sentence are estimated. Timings for uploaded narration use word counts and need closer review.

## Daily schedule

The initial schedule is enabled for seven topics, one per day at **5 pm US Eastern**, starting at the next occurrence of that time. This is a configurable starting choice, with no promise of audience reach. The page shows each topic's date, generation time, local time and output status. Change the time, timezone or first date and click **Save schedule**. Saving snapshots current script edits and includes up to 31 topics in planner order. Scheduled original topics use their matching 3D action scenes by default. Session uploads apply to manual jobs.

The Python process must stay running and the computer must be awake. Closing the browser does not stop rendering. No operating system startup service is installed. After downtime, today's overdue job runs once. Earlier dates are skipped. A date already claimed by the scheduler is not rendered again automatically, including after a restart. Interrupted jobs are marked failed and can be retried manually. Set a new first date to schedule another run after the current plan ends.

This scheduler creates review drafts. Publishing remains manual.

## Output and saved state

Each render creates a unique folder under `web_app/creator-studio/generated/<job-id>/` containing `video.mp4`, `poster.jpg`, `narration.wav`, `script.txt`, `script.json`, `captions.srt`, `timeline.json`, `sentences.json` and `sources.json`. The manifest records media provenance, voice details, caption timing, service cost and audio/video verification. Generated files and server state are excluded from Git.

The server saves schedule and job history to `web_app/creator-studio/.runtime/state.json`. Uploaded media is stored in `.runtime/uploads/`. Planner edits, products and the US view tracker still use browser local storage. Save the schedule to copy script edits into the server's scheduled plan. Manual generation sends the current script directly.

## Voice, assets and costs

Video rendering makes no paid API calls and requires no API keys. Blender is required for 3D action mode. Set STUDIO_BLENDER to its executable path if it is not detected. The installed local copy is in .runtime/tools/Blender.app on this computer. Rendering uses local CPU and disk resources. The server reuses the local Mithi installation from the earlier video work when present. Override its locations when needed.

```bash
STUDIO_MITHI_MODEL=/path/to/mithi-v1-flash \
STUDIO_TTS_PYTHON=/path/to/tts-environment/bin/python \
npm run studio
```

The existing temporary locations are `/tmp/alien-mithi` and `/tmp/alien-tts-env/bin/python`. Temporary files may be removed by the operating system. Install the model in a durable location for ongoing use. The saved source record identifies Mithi v1 Flash, Charvi, and the model card's Apache 2.0 license. When Mithi is unavailable, macOS Samantha supplies a local female preview voice. Review the applicable Apple voice terms before commercial distribution. On another platform, configure Mithi or upload a recording with permission for the intended use. The UI displays the detected voice engine. A job's source record identifies its actual engine and any fallback.

The seven original AI concept images and prompts are saved in `assets/` and `plan.json`. Product suggestions are generic and are not tested endorsements. Add approved affiliate URLs and appropriate disclosures yourself. The renderer includes an on-screen disclosure if a product URL is present. The US view tracker requires manually entered analytics filtered to the United States. The goal of 100 US views in one week is a target that needs publishing and audience testing.

## Validation

```bash
python3 -m unittest discover -s tests -p test_creator_studio.py -v
```

The tests cover schedule persistence, duplicate prevention, missed days, pause behavior, daylight saving changes, script snapshots, upload path validation, caption boundaries, OAuth state validation and credential redaction. Every completed render is decoded with FFmpeg, checked for both audio and video streams, and checked for matching durations. Review the video yourself before public use.


## Daily action-video workflow and live status

Open the [local production controls](http://localhost:8000/creator-studio/operations/) or the [hosted production monitor](https://nifty50-event-agent.netlify.app/creator-studio/). Run `npm run studio` from the repository root and keep the Mac awake. The local worker claims one original daily topic per brand, writes the script, generates male or female Mithi narration and aligns captions to the measured action slots. The device's daily research automation runs at 17:30 India time, before the US production slots. Research and plans are refreshed together for the US Eastern date. Existing jobs preserve their script and source records.

| Platform | Prepare (US Eastern) | Target publish (US Eastern) |
| --- | --- | --- |
| YouTube – Smart Living Studio | 09:00 | 12:00 |
| Instagram – Smart Living Style | 12:00 | 16:00 |
| Facebook – Smart Living Crafts | 15:00 | 19:00 |

`research.json` is the source-backed topic catalog. `daily-plans.json` selects one topic per platform and specifies the original dialogue, visible actions, search prompts and duration for each shot. The dated research is editorial assessment; it contains no claimed live platform view counts. The local dashboard can queue today's jobs immediately, pause daily preparation, and display actual timestamped events.

1. Add a free Pexels API key in Connections to have the worker search for stock footage. Watch and select a clip that genuinely depicts each spoken action, or import owned, licensed or freely AI-generated moving clips with their provenance. The worker automatically assembles the finished video after all shots are present.
2. Review the MP4, source rights, voice, captions and continuity. Choose the publishing action after connecting the correct account. YouTube requires Google OAuth upload permission on the Smart Living Studio channel, Facebook requires a Page publishing token, and Instagram requires the Creator account ID and publishing token plus a publicly accessible MP4 matching the final approved file. Manual publishing and recording a public link are also supported. No publication API has been tested with live brand credentials yet.
3. The local worker sends a narrowly scoped public research/status snapshot to Netlify using a separate server-side token. The host shows a stale heartbeat when the worker is offline. Local credentials are saved under `.runtime`, excluded from the deployment. `npm run deploy:netlify` stages public assets and the three approved pilot videos before deploying to the existing project.

The daily films are produced without paid media calls. The free voice model and FFmpeg are local, and the Pexels key and account permissions can be configured without purchasing an API subscription. If a stock match is unavailable, acquire matching footage manually. When the Mac is off or the local process stops, automatic production pauses. A macOS login-service installer is available at `scripts/install_creator_worker.py` if the machine permits a background service to access the project folder. The current Mac's attempted service could not import the project; use the normal `npm run studio` command.

The first-month experiment tracks a goal of 100 US views across the brands by day seven and a first qualifying affiliate order by day thirty after program approval. Actual geographic views, clicks, orders and net commissions require verified analytics data. Product suggestions are recorded in each research topic for later selection. A qualifying order and commission become a cash payout only once the selected program's payment requirements are satisfied.

## Social account connections

The [first-video pilot](http://localhost:8000/creator-studio/pilot/) contains the three niche films, editable shot plans, source manifests, captions and publication status. The first three posts were published publicly through each platform's website. The local action editor takes a JSON plan with spoken lines and matching action clips, chooses Charvi or Satvik (the `voice` field can override the plan's editorial `tone`), and requires actual video footage for every shot. Measured narration and shot boundaries must fit a 30–60 second film. It does not generate or download provider footage, or publish automatically. Source assets live in `generated/pilot-assets/`. New clips can be generated with a free provider or licensed from a stock library and added to a plan with source and license details.

For example, regenerate a separate copy of the fashion pilot from the repository root:

```bash
python3 -m nexus_video.local_studio.action_video web_app/creator-studio/pilot/instagram.json \
  --media web_app/creator-studio/generated/pilot-assets \
  --out web_app/creator-studio/generated/fashion-review
```

Use `--prepare-only` to generate voice and measure shot timings before sourcing footage, then use `--reuse-voice` with the same unchanged plan. If you edit the spoken lines, synthesize them again. The time-coded plans record the physical action, original video range, duration and source. All renders save an original script, measured caption cues, narration and asset provenance.

The **Social accounts** section links to a [three-platform profile kit](http://localhost:8000/creator-studio/branding/). It contains original avatar/cover PNGs, English descriptions, niche assignments, source details and the verified public account links. YouTube is Smart Living Studio (`@SmartLivingStudioUS`), Instagram is Smart Living Style (`@smartlivingstyleus`), and Facebook is Smart Living Crafts (`@smartlivingcrafts`). All three profiles have their branding and first posts published. Public profile setup and OAuth/API connection are displayed separately.

Regenerate the local artwork with `python3 -m nexus_video.local_studio.brand_assets`. The artwork uses local Pillow and original line drawings, makes no network requests and costs $0 in service fees. The YouTube banner is 2560 × 1440, with its logo and text inside the mobile-safe center. Owner email, passwords and login codes are not included in the public kit.

Open **Social accounts** to connect and verify YouTube, Facebook Pages and linked Instagram professional accounts. These are account connections with read access. Uploading and publishing are not implemented or invoked. The first run does not imply that credentials are valid. Use **Verify connection** to check the provider. The existing YouTube credentials were rejected by Google during the live check, so reconnect before relying on them.

Register the callback URLs shown in the page in your Google and Meta developer apps. Existing YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET and YOUTUBE_REFRESH_TOKEN settings are read from the repository environment. META_APP_ID, META_APP_SECRET and an optional META_ACCESS_TOKEN can be configured through the local setup form or environment. A token can be used as the manual Meta connection fallback. Secrets and acquired tokens are stored with owner-only permissions in .runtime/social.json and are never returned in API status responses or stored in browser local storage. The callback uses one-time state and does not log authorization codes.

Facebook and Instagram accounts still need to be created by the owner. The Meta integration uses a managed Facebook Page linked to an Instagram Business or Creator account. Setup and account creation links are available in the page. The requested read permissions are pages_show_list, pages_read_engagement and instagram_basic. The YouTube connection requests youtube.readonly. Social account creation, provider app registration and account consent require the owner's participation. No service subscription was purchased.

Official references are [Google OAuth](https://developers.google.com/identity/protocols/oauth2/web-server), [YouTube channel identity](https://developers.google.com/youtube/data/reference/rest/v3/channels/list) and [Meta account setup](https://developers.facebook.com/docs/instagram-platform/instagram-api-with-facebook-login/get-started).

Animation outputs also include scene.blend, action-plan.json and actions.mp4 for editing and review. The action scenes are original geometry and animation in nexus_video/local_studio/living_actions.py. Intermediate image frames are removed after a successful export. Voice and final caption sidecars remain saved.

## Realistic cinematic sample using free services

The new cinematic sample uses Google Flow's Veo 3.1 Lite browser generation, a realistic fictional adult woman, and excerpts of the original Charvi female voice. Three eight-second clips were generated using 30 of the account's 50 free daily credits. No paid API generation, credit purchase or subscription was used. The required provider watermark is retained. Prompts, timing and the project link are in cinematic-shot-plan.json.

The first clip exported successfully. Browser media security blocked the other two exports. The available review sample is therefore approximately 8.7 seconds and uses the opening, one practical step and closing from the original voice track. It does not contain the full sorting and measuring sequence. The full three-shot version remains unfinished. The local assembler uses no network connection, API key or external service.

```bash
python3 -m nexus_video.local_studio.cinematic_sample --out web_app/creator-studio/generated/my-cinematic-review
```

The output directory must be new. In the web UI, choose **Realistic AI footage · free cinematic sample** on the original kitchen topic and click **Generate video** to rebuild from the saved footage. Generating new footage through Flow's free allowance remains a browser step. The local server does not call a paid video API. Other topics need their own matching clips and editing plan.

Source footage is saved in cinematic/raw/ and excluded from Git. Review AI hand and object continuity, pronunciation and the provider's terms before commercial publication. Account eligibility, free quotas and watermarks depend on the provider. See [Flow's official free credit information](https://support.google.com/flow/answer/16526234).

## Full 40-second film

The full production plan is cinematic-full-plan.json. The six action slots cover 0–5, 5–12, 12–19, 19–27, 27–35 and 35–40 seconds. The new narration uses the same locally installed Mithi Charvi English female voice, with measured speech duration and short pauses fitted to each slot. Narration and captions are available for review in the new **Full cinematic film** panel.

The missing inputs are the two previously generated eight-second Flow exports for sorting and measuring. Browser media security blocks the agent's retrieval of those exports. The panel accepts a manual download of each clip and enables the full render only when all source files are available. It never substitutes the 8.7-second preview for a requested full film. All importing, narration, editing and export are local and cost no service fees. No paid video API is called.

Rebuild narration alignment from the prepared local voice clips with `python3 -m nexus_video.local_studio.cinematic_full --prepare-only`. Once all three source clips are saved in cinematic/raw/, render with `python3 -m nexus_video.local_studio.cinematic_full --out web_app/creator-studio/generated/my-full-film`, using a new output directory. The web panel submits the same renderer and adds the result to generation history.

The renderer verifies exactly 960 frames at 24 fps, 40-second audio and video, successful decoding, and caption boundaries. Retiming the saved footage provides deliberate slow motion within each action slot. Final visual review of the same woman, hands, objects and action correspondence is still required after the missing clips are imported. An isolated renderer check uses temporary color fixtures only. Those fixtures are not displayed in Creator Studio or presented as the requested film.
