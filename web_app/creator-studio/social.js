"use strict";
async function refreshSocial() {
  try {
    const data = await api("social/status");
    const profileKit = await fetch("./branding/profiles.json", {cache:"no-store"}).then(r=>r.json()).catch(()=>({profiles:[]}));
    $("#social-cards").innerHTML = ["youtube", "facebook", "instagram"].map(provider => {
      const account = data.accounts[provider], meta = provider !== "youtube";
      const profile = profileKit.profiles.find(p=>p.platform === provider);
      const display = {youtube:"YouTube",facebook:"Facebook Pages",instagram:"Instagram"}[provider];
      return `<article class="box social-card"><div class="eyebrow">${display.toUpperCase()}</div><h3>${escapeHtml(account?.name || profile?.name || "Account not connected")}</h3>
        <span class="status-pill">${account?.connected ? "API connected and verified" : profile?.url ? "Profile published · API connection needed" : "Account creation needed"}</span>
        ${profile ? `<p class="muted">${escapeHtml(profile.niche)}</p>` : ""}
        <p class="muted">${escapeHtml(data.lastError[meta ? "meta" : "youtube"] || account?.note || (meta ? "Facebook Page and linked Instagram Business or Creator account." : data.youtubeConfigured ? "Existing Google app credentials detected." : "Google OAuth app setup required."))}</p>
        ${!account?.connected && !profile?.url ? `<p><a href="${{youtube:"https://www.youtube.com/channel_switcher",facebook:"https://www.facebook.com/pages/create",instagram:"https://www.instagram.com/accounts/emailsignup/"}[provider]}" target="_blank" rel="noopener">Create ${provider === "facebook" ? "a Facebook Page" : provider === "instagram" ? "an Instagram account" : "a YouTube channel"} ↗</a></p>` : ""}
        ${!account?.url && profile?.url ? `<p><a href="${escapeHtml(profile.url)}" target="_blank" rel="noopener">Open public profile ↗</a></p>` : ""}
        ${account?.statistics ? `<p class="muted">${Object.entries(account.statistics).map(([key,value]) => `${escapeHtml(key)} · ${escapeHtml(value)}`).join("<br>")}</p>` : ""}
        ${(account?.pages || []).map(page => `<p><a href="${escapeHtml(page.url)}" target="_blank" rel="noopener">${escapeHtml(page.name)} ↗</a></p>`).join("")}
        ${account?.url ? `<p><a href="${escapeHtml(account.url)}" target="_blank" rel="noopener">Open channel ↗</a></p>` : ""}
        <div class="actions"><button class="primary" data-social-connect="${meta ? "meta" : "youtube"}">${account?.connected ? "Reconnect" : "Connect " + (meta ? "via Meta" : "YouTube")}</button>
        <button class="secondary" data-social-verify="${meta ? "meta" : "youtube"}">Verify connection</button></div></article>`;
    }).join("");
    $("#social-callbacks").textContent = `Register these redirect URIs in your apps. Google — ${data.callbacks.youtube} · Meta — ${data.callbacks.meta}`;
  } catch(error) { $("#social-message").textContent = error.message; }
}
$("#social-cards").onclick = async event => {
  const connect = event.target.closest("[data-social-connect]"), verify = event.target.closest("[data-social-verify]");
  if (!connect && !verify) return;
  const button = connect || verify;
  button.disabled = true;
  $("#social-message").textContent = connect ? "Preparing account authorization…" : "Checking the provider…";
  try {
    if (connect) {
      const result = await api("social/connect", {provider:connect.dataset.socialConnect});
      window.location.assign(result.url);
    } else {
      await api("social/verify", {provider:verify.dataset.socialVerify});
      await refreshSocial(); $("#social-message").textContent = "Connection verified with the provider.";
    }
  } catch(error) { $("#social-message").textContent = error.message; }
  finally { button.disabled = false; }
};
$("#social-config").onsubmit = async event => {
  event.preventDefault();
  try {
    await api("social/config", Object.fromEntries(new FormData(event.target)));
    event.target.reset(); await refreshSocial();
    $("#social-message").textContent = "App setup saved on this computer. Click Connect to authorize your account.";
  } catch(error) { $("#social-message").textContent = error.message; }
};
$("#connect-meta-token").onclick = async event => {
  event.target.disabled = true;
  try {
    await api("social/token", {token:$("#meta-access-token").value.trim()});
    $("#meta-access-token").value = ""; await refreshSocial();
    $("#social-message").textContent = "Meta accounts verified and connected.";
  } catch(error) { $("#social-message").textContent = error.message; }
  finally { event.target.disabled = false; }
};
document.querySelector('[data-tab="social"]').addEventListener("click", refreshSocial);
if (new URLSearchParams(location.search).has("connected") || new URLSearchParams(location.search).has("connection")) {
  tabs("social"); refreshSocial();
  if (new URLSearchParams(location.search).get("connection") === "failed") $("#social-message").textContent = "Authorization did not finish. Check the app callback and permissions, then reconnect.";
}
