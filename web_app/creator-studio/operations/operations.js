"use strict";
const $ = selector => document.querySelector(selector);
const esc = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const safeLink = value => { try { const url = new URL(value); return url.protocol === 'https:' && !url.username && !url.password ? esc(url.href) : '#'; } catch { return '#'; } };
const local = ['localhost','127.0.0.1','[::1]'].includes(location.hostname);
const names = {youtube:'Smart Living Studio',instagram:'Smart Living Style',facebook:'Smart Living Crafts'};
const niche = {youtube:'Practical home tips',instagram:'Affordable fashion',facebook:'Quick crafts'};
const formatDate = (date, zone='America/New_York') => date ? new Intl.DateTimeFormat('en-US',{month:'short',day:'numeric',hour:'numeric',minute:'2-digit',second:'2-digit',timeZone:zone,timeZoneName:'short'}).format(new Date(date)) : '—';
const formatLocal = date => date ? new Intl.DateTimeFormat(undefined,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit',timeZoneName:'short'}).format(new Date(date)) : '—';
let model, research, renderedJobs, researchDownload, selectedPlatform='all';
const stages = ['research','script','voice','footage','render','verify','published'];
const stageLabels = ['Research','Script','Voice & captions','Footage','Assembly','Verification','Publish'];
const statusNames = {queued:'Queued',preparing:'Preparing narration',waiting_footage:'Waiting for action clips',rendering:'Assembling video',ready:'Ready for review',approved:'Approved & scheduled',publishing:'Publishing',submitted:'Processing on platform',published:'Published',needs_review:'Review publishing status',failed:'Preparation failed',interrupted:'Interrupted',render_failed:'Assembly failed'};

async function request(path, body) {
  const response = await fetch('/api/studio/pipeline'+path,body===undefined?{cache:'no-store'}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const value = await response.json();
  if (!response.ok) throw Error(value.error || 'Local request failed.');
  return value;
}

async function fetchStatus() {
  if (local) return request('');
  let response;
  try { response = await fetch('/api/creator/status',{cache:'no-store'}); if(response.ok)return await response.json(); } catch {}
  const fallback=await fetch('./status-snapshot.json',{cache:'no-store'});
  if (!fallback.ok) throw Error('No worker status has been synchronized yet.');
  return {...await fallback.json(),snapshotOnly:true};
}

function showSchedule() {
  const heartbeat = model.heartbeatAt ? Date.now()-new Date(model.heartbeatAt).getTime() : Infinity;
  $('#system-status').textContent = local ? 'Local worker connected' : model.snapshotOnly ? 'Saved deployment snapshot' : heartbeat < 20*60000 ? 'Worker recently synchronized' : 'Worker heartbeat stale';
  $('#last-sync').textContent = `Last update: ${formatDate(model.updatedAt)}${model.heartbeatAt?` · Heartbeat: ${formatDate(model.heartbeatAt)}`:''}`;
  $('#schedule-grid').innerHTML=model.schedule.map(s=>{
    const job=model.jobs.find(j=>j.platform===s.platform);
    return `<article><div class="eyebrow">${esc(s.platform)}</div><h3>${esc(names[s.platform])}</h3><p class="muted">${esc(niche[s.platform])}</p><dl><dt>Prepare daily</dt><dd>${esc(s.prepare)} ET</dd><dt>Publish target</dt><dd>${esc(s.publish)} ET</dd></dl>${job?`<p class="status-pill">${esc(statusNames[job.status]||job.status)}</p><p>${esc(job.title)}</p><small>Local start: ${esc(formatLocal(job.scheduledAt))}<br>Local publish target: ${esc(formatLocal(job.publishAt))}</small>`:'<p class="muted">No production claimed yet.</p>'}</article>`;
  }).join('');
  $('#schedule-note').textContent = `Research refresh daily at 5:30 PM IST (before US production slots). Scheduler ${model.enabled?'enabled':'paused'}. ${local ? 'Keep the Mac awake and the local server running.' : 'The hosted monitor reads public progress; the worker and keys stay on the Mac.'}`;
  $('#scheduler-controls').innerHTML=local?`<button class="secondary" id="toggle-schedule">${model.enabled?'Pause schedule':'Resume schedule'}</button><button class="primary" id="queue-now">Prepare today's three videos now</button>`:'<a class="secondary" href="http://localhost:8000/creator-studio/operations/">Open local controls ↗</a>';
}

function jobFlow(job) {
  const seen=new Set(job.events.map(e=>e.stage));
  return `<div class="job-flow">${stages.map((s,i)=>`<span class="${s===job.stage?'active':seen.has(s)?'done':''}">${stageLabels[i]}</span>`).join('')}</div>`;
}

function candidateMarkup(results) {
  return results.map(c=>`<div class="candidate-card"><img alt="Stock candidate preview" src="${safeLink(c.image)}"><div><a target="_blank" rel="noopener" href="${safeLink(c.url)}">Watch clip on Pexels ↗</a><p>${esc(c.author)} · ${esc(c.duration)}s</p><button class="secondary" data-action="candidate" data-id="${esc(c.id)}">Use reviewed clip</button></div></div>`).join('');
}

function shotUI(job, shot, index) {
  const asset=job.plan.assets[shot.asset], ready=Boolean(asset.source);
  return `<article class="shot-editor" data-index="${index}"><h4>Shot ${index+1} · ${esc(shot.name)}</h4><p>${esc(shot.text)}</p><p class="muted">Action: ${esc(shot.action)} · ${esc(shot.seconds||'Measured')}s</p><p class="notice">${ready?'Footage imported':'Waiting for footage'}</p>${ready?`<a href="${safeLink(asset.source)}" target="_blank" rel="noopener">View source</a>`:''}<label>Clip start (seconds)<input class="clip-start" type="number" min="0" step=".1" value="0"></label><label>Clip end (optional)<input class="clip-end" type="number" min="0" step=".1" placeholder="Use shot length"></label><button class="secondary" data-action="search">Find matching Pexels clips</button><div class="candidates">${ready?'':candidateMarkup(job.stockCandidates?.[index]||[])}</div><details><summary>Import your own AI or licensed clip</summary><label>Video file<input class="clip-file" type="file" accept="video/mp4,video/quicktime,video/webm"></label><label>Source URL or original production record<input class="clip-source" placeholder="Provider project or licensed asset"></label><label>Rights / license<input class="clip-license" placeholder="Original AI export or license URL"></label><label>Creator credit<input class="clip-author"></label><label>Footage type<select class="clip-type"><option value="ai">AI-generated moving footage</option><option value="licensed">Licensed footage</option><option value="creator">Own filmed footage</option></select></label><button class="primary" data-action="import">Import reviewed clip</button></details></article>`;
}

function renderJobs() {
  renderedJobs = JSON.stringify(model.jobs.map(j=>[j.id,j.status,j.stage,j.events,j.footageReady]));
  if (!model.jobs.length) { $('#job-list').innerHTML='<div class="box"><p>No scheduled productions have been claimed yet. Research and the three published pilot videos are available below.</p></div>'; return; }
  $('#job-list').innerHTML=model.jobs.map(job=>{
    const folder=`../generated/${esc(job.id)}/`;
    const preview=local?`<div class="job-preview">${job.narrationAvailable?`<p class="muted">Prepared voice and captions</p><audio controls preload="none" src="${folder}narration.wav"></audio> <a href="${folder}captions.srt" download>Captions</a>`:''}${job.videoAvailable?`<p><video controls playsinline preload="metadata" src="${folder}video.mp4"></video></p><div class="actions"><a class="primary" href="${folder}video.mp4" download>MP4</a><a class="secondary" href="${folder}sources.json" download>Sources</a></div>`:''}</div>`:'';
    const editable=local&&['waiting_footage','render_failed'].includes(job.status);
    const publish=local&&['ready','approved','submitted','needs_review'].includes(job.status);
    return `<article class="box ops-job" data-job-id="${esc(job.id)}"><div class="section-head"><div><div class="eyebrow">${esc(job.platform)} · ${esc(job.date)}</div><h3>${esc(job.title)}</h3><p class="muted">${job.duration?`${esc(job.duration)}s · `:''}${esc(job.footageReady||0)}/${esc(job.shotCount||job.plan?.shots.length||0)} action clips · Scheduled ${esc(formatDate(job.scheduledAt))}</p></div><span class="status-pill">${esc(statusNames[job.status]||job.status)}</span></div>${jobFlow(job)}${job.url?`<a class="primary" href="${safeLink(job.url)}" target="_blank" rel="noopener">Watch public video ↗</a>`:''}${preview}
      ${editable?`<details open><summary>Review and acquire moving footage</summary><p class="muted">Open the source video, verify the person actually performs this spoken action, then import the correct range. The last clip automatically starts assembly.</p><div class="shot-grid">${job.plan.shots.map((s,i)=>shotUI(job,s,i)).join('')}</div></details>`:''}
      ${publish?`<details><summary>Publication controls</summary><p>Approved videos can upload at the planned time once the correct account is connected. For Instagram API publication, supply the publicly hosted final MP4 URL.</p>${job.status==='ready'?`<label><input type="checkbox" class="reviewed" style="display:inline;width:auto"> I reviewed the full video, source rights and caption timing.</label>${job.platform==='instagram'?'<label>Public final MP4 URL<input class="hosted-url" type="url"></label>':''}<div class="actions"><button class="primary" data-action="approve">Approve &amp; schedule</button><button class="secondary" data-action="publish-now">Publish now</button></div>`:''}<label>Already published manually? Record video URL<input type="url" class="public-link"></label><button class="secondary" data-action="record">Record public video link</button></details>`:''}
      ${local&&['failed','interrupted','render_failed'].includes(job.status)?'<button class="secondary" data-action="retry">Retry local production</button>':''}
      <details class="block" ${model.jobs.length<4?'open':''}><summary>Step-by-step event history</summary>${job.events.map(e=>`<div class="events"><time datetime="${esc(e.at)}">${esc(formatDate(e.at))}</time><span class="event-stage">${esc(e.stage)}</span><span class="event-message">${esc(e.message)}</span></div>`).join('')}</details></article>`;
  }).join('');
}

function showConnections() {
  $('#connection-summary').textContent=local?`Pexels: ${model.credentials?.pexels?'key configured':'free key required'} · YouTube: ${model.credentials?.youtube?'upload authorized':'brand upload authorization required'} · Facebook: ${model.credentials?.facebook?'token configured, identity checked on publish':'Page publishing token required'} · Instagram: ${model.credentials?.instagram?'credentials configured, hosted video still required':'Creator publishing credentials required'} · Hosted monitor: ${model.sync?.lastSyncedAt?'last synchronized '+formatDate(model.sync.lastSyncedAt):model.sync?.error||'awaiting synchronization'}`:'API credentials and uploads are managed in the local workspace. Public profile links and production status are available here.';
  if(local&&!$('#credentials-form')) $('#local-controls').innerHTML=`<form id="credentials-form" class="credentials-form"><label>Pexels free API key<input type="password" name="PEXELS_API_KEY" autocomplete="off"></label><label>Facebook Page access token<input type="password" name="STUDIO_FACEBOOK_PAGE_ACCESS_TOKEN" autocomplete="off"></label><label>Instagram Creator access token<input type="password" name="STUDIO_INSTAGRAM_ACCESS_TOKEN" autocomplete="off"></label><label>Instagram professional account ID<input name="STUDIO_INSTAGRAM_ACCOUNT_ID" autocomplete="off"></label><button type="submit" class="primary">Save keys locally</button><button type="button" class="secondary" id="youtube-connect">Authorize YouTube upload</button></form><p class="muted">Keys are stored in the local runtime only. The hosted monitor never receives them. <a href="../?connected=setup">Google OAuth app settings</a></p>`;
}

async function refresh(render=true) {
  try {
    model=await fetchStatus();showSchedule();showConnections();
    if(model.research && JSON.stringify(model.research)!==JSON.stringify(research)){research=model.research;showResearch();}
    const current=JSON.stringify(model.jobs.map(j=>[j.id,j.status,j.stage,j.events,j.footageReady]));
    if(render || (current!==renderedJobs && !document.querySelector('.shot-editor input:focus,.shot-editor select:focus,.ops-job input:focus') && ![...document.querySelectorAll('.clip-file')].some(x=>x.files.length)))renderJobs();
  }
  catch(error) { $('#system-status').textContent='Connection unavailable';$('#message').textContent=error.message; }
}

function showResearch() {
  if(!research) return;
  if(researchDownload) URL.revokeObjectURL(researchDownload);
  researchDownload=URL.createObjectURL(new Blob([JSON.stringify(research,null,2)],{type:'application/json'}));
  $('#download-research').href=researchDownload;
  $('#research-window').textContent=research.window;
  $('#research-method').textContent=research.method;
  const list=research.topics.filter(t=>selectedPlatform==='all'||t.platform===selectedPlatform).sort((a,b)=>Object.values(b.scores).reduce((x,y)=>x+y)-Object.values(a.scores).reduce((x,y)=>x+y));
  $('#research-rows').innerHTML=list.map(t=>`<tr><td>${esc(t.platform)}</td><td><button class="topic-button" data-topic="${esc(t.id)}">${esc(t.topic)}</button><p>${esc(t.angle)}</p></td><td class="score">${t.scores.breakoutVelocity}</td><td class="score">${t.scores.searchSaveLongevity}</td><td class="score">${t.scores.smallCreatorWin}</td><td>${t.sources.map(s=>`<a class="source-link" href="${safeLink(research.sources[s]?.url)}" target="_blank" rel="noopener">${esc(research.sources[s]?.date)} · ${esc(research.sources[s]?.title)}</a>`).join('')}</td></tr>`).join('');
}
function topicDetails(id) {
  const t=research.topics.find(item=>item.id===id);
  if(!t)return;
  $('#topic-details').innerHTML=`<article class="topic-details-card"><div class="eyebrow">${esc(t.platform)} · [HYPOTHESIS]</div><h3>${esc(t.topic)}</h3><p>${esc(t.why)}</p><h4>Three hooks</h4><ol>${t.hooks.map(h=>`<li>${esc(h)}</li>`).join('')}</ol><p><strong>Format</strong> · ${esc(t.format)}</p><p><strong>CTA</strong> · ${esc(t.cta)}</p><p><strong>Adapted format</strong> · ${esc(t.borrowedFormat)}</p><h4>Verify live demand next</h4><ul>${t.queries.map(q=>`<li>${esc(q)}</li>`).join('')}</ul><p><strong>Possible affiliate products</strong> · ${t.products.map(esc).join(', ')}</p><p class="muted">Evidence: ${t.sources.map(s=>esc(research.sources[s]?.type)).join(' · ')}</p></article>`;
  $('#topic-details').scrollIntoView({block:'nearest',behavior:'smooth'});
}

async function upload(file) {
  if(!file || file.size>50*1024*1024)throw Error('Select a moving video file under 50 MB.');
  const data=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);reader.onerror=reject;reader.readAsDataURL(file);});
  const response=await fetch('/api/studio/uploads',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({kind:'video',filename:file.name,data})});
  const value=await response.json();if(!response.ok)throw Error(value.error);return value.token;
}

document.addEventListener('click',async event=>{
  const filter=event.target.closest('[data-platform]'), topic=event.target.closest('[data-topic]');
  if(filter){ selectedPlatform=filter.dataset.platform;document.querySelectorAll('.filter').forEach(x=>x.classList.toggle('active',x===filter));showResearch();return; }
  if(topic){topicDetails(topic.dataset.topic);return;}
  if(event.target.id==='refresh-status'){await refresh();return;}
  if(!local)return;
  const button=event.target.closest('button');if(!button)return;
  const action=button.dataset.action, card=button.closest('[data-job-id]'), shot=button.closest('[data-index]');
  if(!action&&!['queue-now','toggle-schedule','youtube-connect'].includes(button.id))return;
  button.disabled=true;$('#message').textContent='Working…';
  try {
    if(button.id==='queue-now')await request('/queue',{});
    else if(button.id==='toggle-schedule')await request('/enable',{enabled:!model.enabled});
    else if(button.id==='youtube-connect'){
      const r=await fetch('/api/studio/social/connect',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({provider:'youtube',publish:true})});const data=await r.json();if(!r.ok)throw Error(data.error);location.assign(data.url);return;
    } else {
      const jobId=card.dataset.jobId,index=shot?Number(shot.dataset.index):null;
      if(action==='search'){
        const results=await request('/search',{jobId,index});
        shot.querySelector('.candidates').innerHTML=results.length?candidateMarkup(results):'No candidates returned. Try an AI-generated or owned video.';
        $('#message').textContent='Open a candidate and confirm it performs the action before selecting.';return;
      }
      if(action==='candidate'||action==='import'){
        const start=Number(shot.querySelector('.clip-start').value||0),end=shot.querySelector('.clip-end').value?Number(shot.querySelector('.clip-end').value):null;
        if(action==='candidate')await request('/candidate',{jobId,index,candidateId:Number(button.dataset.id),start,end});
        else {const metadata={start,end,source:shot.querySelector('.clip-source').value,license:shot.querySelector('.clip-license').value,author:shot.querySelector('.clip-author').value,type:shot.querySelector('.clip-type').value};if(!metadata.source||!metadata.license)throw Error('Add source and license details.'); const token=await upload(shot.querySelector('.clip-file').files[0]);await request('/import',{jobId,index,token,metadata});}
      }else if(action==='retry')await request('/retry',{jobId});
      else if(action==='record')await request('/publication',{jobId,url:card.querySelector('.public-link').value});
      else if(action==='approve'||action==='publish-now'){if(!card.querySelector('.reviewed').checked)throw Error('Review the completed video first.');await request('/approve',{jobId,hostedUrl:card.querySelector('.hosted-url')?.value,publishNow:action==='publish-now'});}
    }
    $('#message').textContent='Saved.';await refresh();
  }catch(error){$('#message').textContent=error.message;}finally{button.disabled=false;}
});
document.addEventListener('submit',async event=>{if(event.target.id!=='credentials-form')return;event.preventDefault();try{await request('/config',Object.fromEntries(new FormData(event.target)));event.target.reset();$('#message').textContent='Credentials saved locally.';await refresh(false);}catch(error){$('#message').textContent=error.message;}});
fetch('../research.json',{cache:'no-store'}).then(r=>r.json()).then(data=>{if(!model?.research){research=data;showResearch();}}).catch(error=>{$('#research-method').textContent=error.message;});
refresh();setInterval(()=>{if(document.visibilityState==='visible')refresh(!local||!document.querySelector('.shot-editor')&&!document.activeElement?.matches('input,textarea,select'));},60000);
