"use strict";
const KEY = "nexus-smart-living-studio-v1";
const $ = s => document.querySelector(s);
const escapeHtml = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const localDate = () => { const d = new Date(); return [d.getFullYear(),String(d.getMonth()+1).padStart(2,"0"),String(d.getDate()).padStart(2,"0")].join("-"); };
const dayOffset = (date, n) => { const d = new Date(date+"T00:00:00Z"); d.setUTCDate(d.getUTCDate()+n); return d.toISOString().slice(0,10); };
let saved;
try { saved = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch { saved = {}; }
const state = { start: saved.start || localDate(), edits: saved.edits || {}, custom: saved.custom || [], metrics: saved.metrics || {} };
const persist = () => { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch { alert("Browser storage is full or unavailable."); } };
let original = [], selected = 1, currentTab = "generation";
const media = new Map();
const topicList = () => [...original, ...state.custom];
const topic = () => {
  const base = topicList().find(x => x.day === selected);
  return {...base, ...(state.edits[selected] || {})};
};
const baseTopic = () => topicList().find(x => x.day === selected);
const files = () => { if (!media.has(selected)) media.set(selected, {}); return media.get(selected); };
const imageUrl = () => files().image || (selected <= 7 ? "./assets/day"+selected+".jpg" : "");
const unchanged = () => selected <= 7 && !files().image && !files().video && !files().audio && topic().script === baseTopic().script;
const notice = msg => { const n = $("#editor-notice"); if (n) n.textContent = msg; };
function edit(field, value) {
  state.edits[selected] = {...(state.edits[selected] || {}), [field]: value};
  persist();
}
function tabs(tab) {
  currentTab = tab;
  document.querySelectorAll(".tab-panel").forEach(p => p.classList.toggle("hidden", p.id !== tab));
  document.querySelectorAll("[data-tab]").forEach(b => b.classList.toggle("active", b.dataset.tab === tab));
  if (tab === "analytics") renderMetrics();
}
document.querySelectorAll("[data-tab]").forEach(b => b.addEventListener("click", () => tabs(b.dataset.tab)));

function renderDays() {
  $("#days").innerHTML = topicList().map(x => `<button class="day ${x.day===selected?"selected":""}" data-day="${x.day}" aria-pressed="${x.day===selected}">
    ${x.day<=7 ? `<img src="./assets/day${x.day}.jpg" alt="" loading="lazy">` : '<div style="height:95px;background:#263a31;display:grid;place-items:center;color:#b9ef9c">New topic</div>'}
    <span class="day-body"><small>DAY ${String(x.day).padStart(2,"0")}</small><strong>${escapeHtml(x.title)}</strong></span>
  </button>`).join("");
  $("#days").querySelectorAll("[data-day]").forEach(b => b.onclick = () => { selected=Number(b.dataset.day); renderDays(); renderEditor(); });
}
function renderEditor() {
  const x = topic(), m = files(), products = x.products || [];
  $("#editor").innerHTML = `<div>
    <div class="preview" id="preview">${m.video ? `<video controls muted playsinline src="${escapeHtml(m.video)}"></video>` : imageUrl() ? `<img src="${escapeHtml(imageUrl())}" alt="Visual concept for ${escapeHtml(x.title)}">` : '<p class="muted">Upload a visual to preview</p>'}</div>
    <div class="preview-actions">
      ${selected<=7 ? `<button class="secondary" id="preview-video">Preview starter MP4</button><a class="primary" href="./videos/day${selected}.mp4" download>Starter MP4</a>
      <a class="secondary" href="./assets/day${selected}.jpg" download>Image</a>` : ""}
    </div>
    <label>Replace visual<input id="image-file" type="file" accept="image/*"></label>
    <label>Use real video footage<input id="video-file" type="file" accept="video/*"></label>
    <label>Replace voice track<input id="audio-file" type="file" accept="audio/*"></label>
    <p class="muted">Uploaded files stay in this tab. Use an image and audio you have rights to use.</p>
    <button id="export-draft" class="primary">Export WebM draft</button>
    <p class="notice" id="editor-notice" role="status" aria-live="polite"></p>
  </div>
  <div>
    <div class="eyebrow">${escapeHtml(x.category)} · ENGLISH</div>
    <h2>${escapeHtml(x.title)}</h2>
    <p class="muted">Original concept draft · Instagram Reel / YouTube Short</p>
    <button class="primary" id="open-generation">Generate this video →</button>
    <div class="block"><h3>English dialogue</h3>
      <label>Editable script<textarea id="script-edit" rows="7">${escapeHtml(x.script)}</textarea></label>
      <p class="muted">An edited script needs a matching uploaded voice track for export.</p>
    </div>
    <div class="block"><h3>Shot plan</h3>
      <ol>${(x.shots || ["Opening visual","Main idea","Closing visual"]).map(s=>`<li>${escapeHtml(s)}</li>`).join("")}</ol>
    </div>
    <div class="block"><h3>Image generation prompt</h3>
      <textarea id="prompt-edit" rows="3" aria-label="Image prompt">${escapeHtml(x.visualPrompt)}</textarea>
      <div class="actions"><button class="secondary" id="copy-prompt">Copy prompt</button><button class="secondary" id="cover-card">Make cover image</button></div>
      <p class="muted">Starter artwork is an AI concept. Copy the prompt to your image generator for a new scene.</p>
    </div>
    <div class="block"><h3>Product shelf</h3>
      <p class="muted">Add approved affiliate URLs for relevant products. Disclose paid relationships.</p>
      <div id="products">${products.map((p,i)=>`<div class="product-row">
        <label>Product<input data-product-name="${i}" value="${escapeHtml(p.name || p)}"></label>
        <label>Affiliate URL<input data-product-url="${i}" type="url" placeholder="https://…" value="${escapeHtml(p.url || "")}"></label>
      </div>`).join("")}</div>
      <button class="secondary" id="add-product">+ Product</button>
      <button class="secondary" id="copy-caption">Copy post caption</button>
    </div>
  </div>`;
  $("#script-edit").oninput = e => edit("script", e.target.value);
  $("#open-generation").onclick = () => { tabs("generation"); populateGeneration(); $("#generate-video").scrollIntoView({behavior:"smooth",block:"center"}); };
  $("#prompt-edit").oninput = e => edit("visualPrompt", e.target.value);
  const saveProducts = () => {
    const list = [...document.querySelectorAll("[data-product-name]")].map((el,i) => ({
      name: el.value, url: document.querySelector(`[data-product-url="${i}"]`).value
    }));
    edit("products", list);
  };
  $("#products").querySelectorAll("input").forEach(el => el.oninput = saveProducts);
  $("#add-product").onclick = () => {
    const list = [...document.querySelectorAll("[data-product-name]")].map((el,i)=>({name:el.value,url:document.querySelector(`[data-product-url="${i}"]`).value}));
    edit("products",[...list,{name:"",url:""}]); renderEditor();
  };
  $("#copy-caption").onclick = async () => {
    const x=topic(), links=[];
    for(const p of (x.products || [])) {
      if(!p.url) continue;
      try {
        const url=new URL(p.url);
        if(url.protocol!=="https:") throw Error();
        links.push((p.name || "Product")+" — "+url.href);
      } catch { notice("Use complete HTTPS URLs for product links."); return; }
    }
    const caption=[x.title, x.script, "AI visual concept.", ...(links.length ?
      ["I may earn a commission if you buy through these links.",...links] : [])].join("\n\n");
    try { await navigator.clipboard.writeText(caption); notice("Caption copied. Review disclosures before posting."); }
    catch { notice("Clipboard unavailable in this browser."); }
  };
  $("#copy-prompt").onclick = async () => {
    try { await navigator.clipboard.writeText($("#prompt-edit").value); notice("Prompt copied."); }
    catch { $("#prompt-edit").select(); notice("Select and copy the prompt."); }
  };
  $("#image-file").onchange = e => {
    const f=e.target.files[0]; if (!f) return;
    if (m.image) URL.revokeObjectURL(m.image);
    if (m.video) { URL.revokeObjectURL(m.video); delete m.video; }
    m.image=URL.createObjectURL(f); m.imageFile=f; delete m.videoFile; renderEditor(); notice("Custom image loaded for this session.");
  };
  $("#video-file").onchange = e => {
    const f=e.target.files[0]; if (!f) return;
    if (m.video) URL.revokeObjectURL(m.video);
    m.video=URL.createObjectURL(f); m.videoFile=f; renderEditor(); notice("Footage loaded for this session. Its original audio is muted in the export.");
  };
  $("#audio-file").onchange = e => {
    const f=e.target.files[0]; if (!f) return;
    m.audio=f; notice("Voice track loaded for this session.");
  };
  if ($("#preview-video")) $("#preview-video").onclick = () => {
    if (!unchanged()) { notice("The starter MP4 uses the original script and image."); }
    $("#preview").innerHTML = `<video controls autoplay playsinline src="./videos/day${selected}.mp4"></video>`;
  };
  $("#cover-card").onclick = makeCover;
  $("#export-draft").onclick = exportDraft;
}
function loadImage(src) {
  return new Promise((resolve,reject)=>{ const im=new Image(); im.onload=()=>resolve(im); im.onerror=reject; im.src=src; });
}
function paint(ctx, im, title, progress=0, visualLabel="AI VISUAL CONCEPT", affiliate=false) {
  const width=im.videoWidth || im.width, height=im.videoHeight || im.height;
  const w=720,h=1280, scale=Math.max(w/width,h/height)*(1+.06*progress);
  const iw=width*scale, ih=height*scale;
  ctx.drawImage(im,(w-iw)/2,(h-ih)/2,iw,ih);
  const gradient=ctx.createLinearGradient(0,750,0,1280); gradient.addColorStop(0,"rgba(10,25,21,0)");gradient.addColorStop(1,"rgba(10,25,21,.94)");
  ctx.fillStyle=gradient;ctx.fillRect(0,750,w,530);
  ctx.fillStyle="#c6f3a8";ctx.font="bold 24px system-ui";ctx.fillText("SMART LIVING STUDIO",40,1000);
  ctx.fillStyle="white";ctx.font="bold 52px system-ui";
  let line="", y=1075;
  for(const word of title.split(/\s+/)){const next=line?line+" "+word:word;if(ctx.measureText(next).width>640 && line){ctx.fillText(line,40,y);y+=60;line=word;}else line=next;}
  if(line)ctx.fillText(line,40,y);
  ctx.font="20px system-ui";ctx.fillText(visualLabel,40,1240);
  if(affiliate) {
    ctx.fillStyle="#13251e";ctx.fillRect(32,890,656,50);
    ctx.fillStyle="white";ctx.font="bold 23px system-ui";ctx.fillText("Affiliate links · I may earn a commission",46,923);
  }
}
function download(blob,name) {
  const url=URL.createObjectURL(blob), a=document.createElement("a");a.href=url;a.download=name;a.click();
  setTimeout(()=>URL.revokeObjectURL(url),30000);
}
async function makeCover() {
  try {
    if(!imageUrl()) throw Error("Upload an image first.");
    const im=await loadImage(imageUrl()), c=document.createElement("canvas");c.width=720;c.height=1280;
    paint(c.getContext("2d"),im,topic().title);
    c.toBlob(b=>{if(b)download(b,"smart-living-cover.png");},"image/png");
  } catch(e){notice(e.message || "Could not create cover.");}
}
async function exportDraft() {
  const button=$("#export-draft"); button.disabled=true;
  let audioCtx, stream, source, footage;
  try {
    if(!window.MediaRecorder)throw Error("This browser does not support video recording.");
    const x=topic(), m=files();
    if(!imageUrl() && !m.video)throw Error("Upload an image or video first.");
    if(!m.audio && (selected>7 || x.script!==baseTopic().script))throw Error("Upload a recording matching the edited script.");
    notice("Preparing video…");
    let im;
    if(m.video) {
      footage=document.createElement("video");footage.src=m.video;footage.muted=true;
      footage.loop=true;footage.playsInline=true;await footage.play();im=footage;
    } else im=await loadImage(imageUrl());
    const blob=m.audio || await (await fetch("./voices/"+String(selected).padStart(2,"0")+".wav")).blob();
    audioCtx=new AudioContext(); await audioCtx.resume();
    const buffer=await audioCtx.decodeAudioData(await blob.arrayBuffer());
    if(buffer.duration>120)throw Error("Use a voice track under two minutes.");
    const dest=audioCtx.createMediaStreamDestination();
    source=audioCtx.createBufferSource();source.buffer=buffer;source.connect(dest);
    const canvas=document.createElement("canvas");canvas.width=720;canvas.height=1280;
    const ctx=canvas.getContext("2d");
    const visualLabel=m.video ? "CREATOR FOOTAGE" : m.image ? "CREATOR VISUAL" : "AI VISUAL CONCEPT";
    const affiliate=(x.products || []).some(p=>Boolean(p.url && p.url.trim()));
    paint(ctx,im,x.title,0,visualLabel,affiliate);
    stream=canvas.captureStream(24);
    dest.stream.getAudioTracks().forEach(t=>stream.addTrack(t));
    const mime=["video/webm;codecs=vp9,opus","video/webm;codecs=vp8,opus","video/webm"].find(t=>MediaRecorder.isTypeSupported(t));
    if(!mime)throw Error("WebM recording is unavailable in this browser.");
    const rec=new MediaRecorder(stream,{mimeType:mime}), chunks=[];
    const done=new Promise((resolve,reject)=>{rec.ondataavailable=e=>{if(e.data.size)chunks.push(e.data);};rec.onstop=resolve;rec.onerror=reject;});
    rec.start();source.start(audioCtx.currentTime+.15);
    const start=performance.now(), duration=buffer.duration+.6;
    await new Promise(resolve=>{
      function draw(){const elapsed=(performance.now()-start)/1000;paint(ctx,im,x.title,Math.min(1,elapsed/duration),visualLabel,affiliate);
        notice("Rendering draft… "+Math.min(100,Math.round(elapsed/duration*100))+"%");
        if(elapsed<duration)requestAnimationFrame(draw);else resolve();}
      requestAnimationFrame(draw);
    });
    rec.stop();await done;
    download(new Blob(chunks,{type:"video/webm"}),"smart-living-day-"+selected+".webm");
    notice("Draft exported. Review it before publishing.");
  } catch(e){notice(e.message || "Could not export the draft.");}
  finally { if(footage)footage.pause(); if(stream)stream.getTracks().forEach(t=>t.stop()); if(audioCtx)await audioCtx.close();button.disabled=false; }
}

function renderMetrics() {
  const end=dayOffset(state.start,6);
  const entries=Object.entries(state.metrics).map(([key,views])=>{
    const [date,platform]=key.split("|");return {date,platform,views,key};
  }).filter(x=>x.date>=state.start && x.date<=end).sort((a,b)=>a.date.localeCompare(b.date)||a.platform.localeCompare(b.platform));
  const total=entries.reduce((n,x)=>n+Number(x.views),0);
  const percent=Math.min(100,total);
  $("#metric-summary").innerHTML=`<div class="big-number">${total} <span style="font-size:18px;color:var(--muted)">/ 100 US views</span></div>
    <div class="meter" role="progressbar" aria-label="US view goal" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${percent}"><span style="width:${percent}%"></span></div>
    <p class="muted">${state.start} to ${end} · ${Math.max(0,100-total)} views remaining</p>`;
  $("#metric-rows").innerHTML=entries.length ? entries.map(x=>`<div class="metric-entry"><span>${x.date} · ${escapeHtml(x.platform)} · <strong>${x.views} US views</strong></span><button class="secondary" data-remove="${escapeHtml(x.key)}">Remove</button></div>`).join("") : '<p class="muted">No US analytics entries yet.</p>';
  $("#metric-rows").querySelectorAll("[data-remove]").forEach(b=>b.onclick=()=>{delete state.metrics[b.dataset.remove];persist();renderMetrics();});
  const strip=$("#goal-strip");
  if(strip)strip.innerHTML=`<div><span class="eyebrow">WEEK ONE GOAL</span><strong>${total} / 100 US views</strong></div>
    <div class="goal-meter"><div class="meter"><span style="width:${percent}%"></span></div><small>7 days · manually tracked</small></div>
    <button class="secondary" id="open-tracker">Track views →</button>`;
  if($("#open-tracker"))$("#open-tracker").onclick=()=>tabs("analytics");
}
$("#start-date").value=state.start;
$("#start-date").onchange=e=>{
  if(!e.target.value)return;
  state.start=e.target.value;persist();renderMetrics();
  const date=$("#metric-form [name=date]");date.min=state.start;date.max=dayOffset(state.start,6);date.value=state.start;
};
const metricDate=$("#metric-form [name=date]");
metricDate.min=state.start;metricDate.max=dayOffset(state.start,6);metricDate.value=state.start;
$("#metric-form").onsubmit=e=>{
  e.preventDefault();
  const f=new FormData(e.target), date=String(f.get("date")), platform=String(f.get("platform")), views=Number(f.get("views"));
  if(date<state.start || date>dayOffset(state.start,6) || !Number.isSafeInteger(views) || views<0)return;
  state.metrics[date+"|"+platform]=views;persist();renderMetrics();e.target.elements.views.value="";
};

$("#new-idea").onclick=()=>{$("#idea-form").classList.remove("hidden");$("#idea-form [name=title]").focus();};
$("#cancel-idea").onclick=()=>$("#idea-form").classList.add("hidden");
const suggestions=[
  ["Entryway drop zone","Small spaces","Shoes and keys taking over the doorway? Measure the space first. Choose a tray for keys and a compact place for shoes. Keep the walking path clear. Try the layout with items you already own.","Entryway tray, Narrow shoe rack"],
  ["A better video call corner","Desk setups","Does your video call background feel busy? Face a soft light source and move distracting items out of frame. Raise your camera toward eye level if your setup allows. Check the view before your next call.","Laptop stand, Desk lamp"],
  ["A renter's window corner","Budget upgrades","Want a cozy reading corner? Start with the natural light in your room. Try a chair you already own and add a small lamp for evenings. Check the walkway before moving furniture.","Reading lamp, Small side table"],
  ["A simple smart plug setup","Smart home","Consider a smart plug for a compatible lamp. Check the plug rating and the lamp requirements first. Follow the manufacturer's setup instructions and keep manual control available.","Smart plug, Table lamp"],
  ["The pantry shelf reset","Small spaces","Start with one pantry shelf. Group similar items and place frequently used ingredients where you can reach them. Measure before adding bins. Keep labels visible and follow storage instructions.","Pantry bins, Shelf labels"]
];
let suggestionIndex=0;
const suggest=document.createElement("button");
suggest.type="button";suggest.className="secondary";suggest.textContent="Suggest an idea";
$("#idea-form h3").after(suggest);
suggest.onclick=()=>{
  const [title,category,script,products]=suggestions[suggestionIndex++%suggestions.length];
  const f=$("#idea-form");
  f.elements.title.value=title;f.elements.category.value=category;f.elements.script.value=script;
  f.elements.products.value=products;f.elements.visualPrompt.value="Vertical realistic editorial lifestyle photograph illustrating "+title.toLowerCase()+", modest US rental apartment, natural light, no text or logos.";
};
$("#idea-form").onsubmit=e=>{
  e.preventDefault();const f=new FormData(e.target), day=Math.max(7,...topicList().map(x=>x.day))+1;
  state.custom.push({day,title:String(f.get("title")).trim(),category:String(f.get("category")),
    script:String(f.get("script")),visualPrompt:String(f.get("visualPrompt")),
    products:String(f.get("products")).split(",").map(s=>s.trim()).filter(Boolean),
    shots:["Introduce the problem","Show the approach","Reveal the result"]});
  persist();selected=day;e.target.reset();e.target.classList.add("hidden");renderDays();renderEditor();
};

(async()=>{
  try {
    const r=await fetch("./plan.json");if(!r.ok)throw Error("Could not load the content plan.");
    original=await r.json();renderDays();renderEditor();renderMetrics();
    window.dispatchEvent(new Event("studio-ready"));
  } catch(e) { $("#editor").textContent=e.message; }
})();
