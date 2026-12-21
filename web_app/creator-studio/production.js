"use strict";
let productionState, activeJobId, displayedResult, pollTimer, renderBusy = false, scheduleDirty = false;
const api = async (path, body) => {
  const response = await fetch("/api/studio/" + path, body === undefined ? {cache:"no-store"} : {
    method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)
  });
  let value;
  try { value = await response.json(); } catch { throw Error("The video backend is offline. Start it with npm run studio."); }
  if (!response.ok) throw Error(value.error || "The video server could not finish this request.");
  return value;
};
const formatTime = (value, zone, withDate = false) => new Intl.DateTimeFormat(undefined, {
  ...(withDate ? {month:"short", day:"numeric"} : {}), hour:"numeric", minute:"2-digit", timeZoneName:"short",
  ...(zone ? {timeZone:zone} : {})
}).format(new Date(value));
function populateGeneration() {
  $("#generate-topic").innerHTML = topicList().map(x => `<option value="${x.day}">${escapeHtml(x.title)}</option>`).join("");
  $("#generate-topic").value = String(selected);
  $("#generate-script").value = topic().script;
  $("#generate-mode").value = topic().visualMode || (selected === 1 ? "cinematic" : "animation");
  $("#cinematic-guide").classList.toggle("hidden", $("#generate-mode").value !== "cinematic");
}
function selectGeneration(day) {
  selected = Number(day);
  populateGeneration(); renderDays(); renderEditor();
  $("#generate-visual").value = ""; $("#generate-audio").value = "";
}
function renderSchedule() {
  const data = productionState, setting = data.schedule;
  if (!scheduleDirty) {
    $("#schedule-start").value = setting.startDate;
    $("#schedule-time").value = setting.time;
    $("#schedule-zone").value = setting.timezone;
    $("#schedule-enabled").checked = setting.enabled;
  }
  $("#schedule-state").textContent = setting.enabled ? "Daily generation on" : "Paused";
  $("#next-generation").textContent = data.nextRun ?
    `Next video — ${data.nextRun.title} · ${formatTime(data.nextRun.at, setting.timezone, true)} (${formatTime(data.nextRun.at, undefined, true)} your time)` :
    setting.enabled ? "No upcoming slots remain. Set a new first day to start another run." : "Daily generation is paused. You can still generate a video now.";
  $("#schedule-rows").innerHTML = data.slots.map((slot, index) => {
    const job = data.jobs.find(j => j.id === slot.jobId);
    return `<tr><td>${index + 1}</td><td><strong>${escapeHtml(slot.title)}</strong></td><td>${escapeHtml(formatTime(slot.at, setting.timezone, true))}</td><td>${escapeHtml(formatTime(slot.at, undefined, true))}</td><td>${job?.files ? `<button class="text-button" data-watch="${job.id}">Watch MP4</button>` : escapeHtml(slot.status === "scheduled" && !setting.enabled ? "Paused" : slot.status)}</td></tr>`;
  }).join("");
}
function renderJob(job) {
  if (!job) return;
  $("#job-status").textContent = job.status === "complete" ? "Ready to review" : job.status;
  $("#render-progress").classList.toggle("hidden", job.status === "complete");
  $("#job-progress").value = job.progress;
  $("#job-message").textContent = job.error || job.message;
  if (job.status === "failed") $("#job-message").classList.add("error-text");
  else $("#job-message").classList.remove("error-text");
  if (job.status === "complete" && displayedResult !== job.id) {
    displayedResult = job.id;
    $("#generated-player").innerHTML = `<video controls playsinline preload="metadata" poster="${job.files.poster}" src="${job.files.video}"></video>`;
    $("#generated-downloads").innerHTML = '<button class="primary" id="play-generated">Play video</button>' + [["video","Download MP4"],["script","Script"],["captions","Captions"],["sources","Sources"],["narration","Voice"],...(job.files.scene ? [["scene","3D scene"],["actions","Action timing"]] : [])].map(([key,label]) =>
      `<a class="${key === "video" ? "primary" : "secondary"}" download href="${job.files[key]}">${label}</a>`).join("");
    const player = $("#generated-player video"), playButton = $("#play-generated");
    playButton.onclick = async () => { try { if(player.paused) await player.play(); else player.pause(); } catch(error) { $("#generate-message").textContent = error.message; } };
    player.onplay = () => { playButton.textContent = "Pause video"; };
    player.onpause = () => { playButton.textContent = "Play video"; };
    player.onended = () => { playButton.textContent = "Play video"; };
    $("#generated-note").textContent = `${job.title} · ${Number(job.result.duration).toFixed(1)}s · ${job.result.voice}. ${job.result.visualMode === "REALISTIC AI VIDEO" ? "Realistic AI-generated human footage. Free Flow credits, $0 service cost. Provider watermark retained." : job.result.visualMode === "AI VISUAL CONCEPT" ? "AI concept artwork with camera movement." : job.result.visualMode === "ORIGINAL 3D ANIMATION" ? "Original 3D actions timed to the spoken sentences." : "Creator supplied visual."} Captions use measured sentence timing with estimated phrase timing. ${job.result.warning || ""}`;
  }
  if (job.status !== "complete" && displayedResult) {
    displayedResult = null;
    $("#generated-player").innerHTML = '<div><span class="play-symbol">◌</span><p>Your video is being generated.</p><small>Progress updates automatically. You can leave this page open.</small></div>';
    $("#generated-downloads").innerHTML = "";
  }
}
function renderHistory() {
  $("#job-history").innerHTML = productionState.jobs.length ? productionState.jobs.map(job => `
    <article class="history-row"><div><strong>${escapeHtml(job.title)}</strong><p class="muted">${escapeHtml(formatTime(job.createdAt, undefined, true))} · ${escapeHtml(job.trigger)} · ${escapeHtml(job.status)}${job.result ? ` · ${job.result.duration}s · ${job.result.visualMode === "REALISTIC AI VIDEO" ? "Realistic AI video · free" : job.result.visualMode === "ORIGINAL 3D ANIMATION" ? "3D action video" : job.result.visualMode === "AI VISUAL CONCEPT" ? "Earlier concept draft" : "Uploaded visual"}` : ""}</p></div>
    <div class="actions">${job.status === "complete" ? `<button class="secondary" data-watch="${job.id}">Watch</button><a class="primary" download href="${job.files.video}">MP4</a>` : job.status === "failed" ? `<button class="secondary" data-retry="${job.id}">Retry</button>` : `<span>${job.progress}%</span>`}</div></article>`).join("") : '<p class="muted">No videos generated yet. Click Generate video to create your first MP4.</p>';
}
async function refreshProduction() {
  try {
    productionState = await api("status");
    $("#connection").className = "connection online";
    $("#connection").textContent = "Renderer online · Daily scheduler running while this server stays open";
    const ready = productionState.capabilities.ffmpeg && productionState.capabilities.ffprobe;
    $("#generate-video").disabled = !ready || renderBusy;
    $("#save-schedule").disabled = false;
    $("#render-cost").textContent = `${productionState.capabilities.voice}. ${productionState.capabilities.serviceCost}. No API keys. ${ready ? "" : "Install FFmpeg and ffprobe to generate videos."}`;
    renderSchedule(); renderHistory();
    if (!activeJobId) activeJobId = productionState.jobs[0]?.id;
    renderJob(productionState.jobs.find(job => job.id === activeJobId));
  } catch (error) {
    $("#connection").className = "connection offline";
    $("#connection").textContent = error.message;
    $("#generate-video").disabled = true;
    $("#save-schedule").disabled = true;
  }
}
async function uploadMedia(kind, file) {
  if (file.size > 50 * 1024 * 1024) throw Error("Use files smaller than 50 MB.");
  const encoded = await new Promise((resolve,reject) => { const reader = new FileReader(); reader.onload = () => resolve(reader.result.split(",")[1]); reader.onerror = reject; reader.readAsDataURL(file); });
  return (await api("uploads", {kind, filename:file.name, data:encoded})).token;
}
async function generateVideo() {
  renderBusy = true;
  $("#generate-video").disabled = true;
  $("#generate-message").textContent = "Submitting your render…";
  try {
    edit("script", $("#generate-script").value.trim()); edit("visualMode", $("#generate-mode").value);
    const item = topic(), uploads = {}, m = files();
    const visual = $("#generate-visual").files[0] || m.videoFile || m.imageFile;
    const audio = $("#generate-audio").files[0] || m.audio;
    if (visual) {
      const kind = visual.type.startsWith("video/") ? "video" : "image";
      $("#generate-message").textContent = "Uploading your visual to the local renderer…";
      uploads[kind] = await uploadMedia(kind, visual);
    }
    if (audio) uploads.audio = await uploadMedia("audio", audio);
    const job = await api("jobs", {topic:item, uploads});
    activeJobId = job.id;
    $("#generate-message").textContent = "Job created. Follow progress on the right.";
    await refreshProduction();
  } catch (error) { $("#generate-message").textContent = error.message; }
  finally { renderBusy = false; $("#generate-video").disabled = !productionState; }
}
function setupProduction() {
  populateGeneration();
  $("#generate-topic").onchange = e => selectGeneration(e.target.value);
  $("#generate-script").oninput = e => edit("script", e.target.value);
  $("#generate-mode").onchange = e => { edit("visualMode", e.target.value); $("#cinematic-guide").classList.toggle("hidden", e.target.value !== "cinematic"); };
  $("#generate-video").onclick = generateVideo;
  $("#draft-topic").onclick = () => {
    const title = $("#generate-title").value.trim(), category = $("#generate-category").value;
    if (!title) { $("#generate-message").textContent = "Enter your topic first."; return; }
    const example = original.find(x => x.category === category), day = Math.max(...topicList().map(x => x.day)) + 1;
    const body = {
      "Small spaces":"Start by clearing the area. Measure the space and leave the walking path open. Group the items you use every day and give them one easy place to live. Try the layout with things you already own before buying storage.",
      "Desk setups":"Clear the desk surface first. Keep your daily tools within reach and return occasional items to storage. Route charging cables along the back edge with enough slack to move your devices. Check the view from your chair before choosing accessories.",
      "Smart home":"Choose one everyday routine you want to simplify. Check device compatibility and follow the manufacturer's setup instructions. Try a schedule that fits your routine and keep manual control available. Test the setup before adding more devices.",
      "Budget upgrades":"Pick one area to improve. Measure it and try rearranging things you already own. Write down what is still missing before choosing an accessory. If you rent, check your lease before mounting anything or changing fixtures.",
      "Home routines":"Choose one small area to reset. Return loose items to their usual places. Use a cleaning method suitable for the surface and follow the product directions. Put supplies away safely and choose one manageable task for tomorrow."
    }[category];
    state.custom.push({...example, day, assetDay:example.day, title, category, visualMode:"concept",
      script:`Let's plan ${title.replace(/[.!?]+$/, "").toLowerCase()}. ${body} Save this idea for your next home reset.`,
      visualPrompt:`Original concept for ${title}. Modest US rental home, natural light, no text or logos.`});
    persist(); selectGeneration(day);
    $("#generate-message").textContent = "Template draft created in Concept mode. For an action video, upload footage matching these steps. The seven original topics have ready 3D action scenes.";
  };
  $("#schedule-form").oninput = () => { scheduleDirty = true; };
  $("#schedule-form").onsubmit = async event => {
    event.preventDefault();
    try {
      $("#save-schedule").disabled = true;
      productionState = await api("schedule", {enabled:$("#schedule-enabled").checked,
        time:$("#schedule-time").value, timezone:$("#schedule-zone").value, startDate:$("#schedule-start").value,
        topics:topicList().map(x => ({...x, ...(state.edits[x.day] || {})})).slice(0,31)});
      scheduleDirty = false; renderSchedule();
      $("#schedule-message").textContent = "Schedule saved on this computer. The daily renderer will use these topics and scripts.";
    } catch (error) { $("#schedule-message").textContent = error.message; }
    finally { $("#save-schedule").disabled = false; }
  };
  $("#refresh-jobs").onclick = refreshProduction;
  $("#generation").addEventListener("click", async event => {
    const watch = event.target.closest("[data-watch]"), retry = event.target.closest("[data-retry]");
    if (watch) { activeJobId = watch.dataset.watch; renderJob(productionState.jobs.find(j => j.id === activeJobId)); $("#generated-player").scrollIntoView({behavior:"smooth",block:"center"}); }
    if (retry) {
      try {
        const previous = productionState.jobs.find(j => j.id === retry.dataset.retry);
        activeJobId = (await api("jobs", {topic:previous.topic, uploads:previous.uploads})).id;
        await refreshProduction();
      } catch(error) { $("#generate-message").textContent = error.message; }
    }
  });
  refreshProduction();
  pollTimer = setInterval(refreshProduction, 2000);
  document.querySelector('[data-tab="generation"]').addEventListener("click", populateGeneration);
}
if (original.length) setupProduction();
else window.addEventListener("studio-ready", setupProduction, {once:true});
