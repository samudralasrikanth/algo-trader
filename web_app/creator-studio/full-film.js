"use strict";
let fullFilmState, fullFilmSignature;
async function refreshFullFilm() {
  try {
    fullFilmState = await api("cinematic40");
    $("#full-film-status").textContent = fullFilmState.ready ? "Ready to render" : "Waiting for source clips";
    $("#generate-full-film").disabled = !fullFilmState.ready;
    $("#full-film-message").textContent = fullFilmState.ready ? "All clips and the 40-second female narration are ready. Generate the complete film at no service cost." :
      `The 40-second ${fullFilmState.narrationReady ? "female narration is ready" : "narration is being prepared"}. ${fullFilmState.missing.length} source clips still need importing.`;
    if (fullFilmState.narrationReady && !$("#full-film-audio audio")) {
      $("#full-film-audio").innerHTML = `<label>Preview the full female narration<audio controls preload="metadata" src="${fullFilmState.narrationUrl}"></audio></label>`;
    }
    const signature = JSON.stringify(fullFilmState.missing);
    if (signature !== fullFilmSignature) {
      fullFilmSignature = signature;
      $("#full-film-imports").innerHTML = fullFilmState.missing.map(name => `<label>${name === "02-sort.mp4" ? "Sorting and shelf-riser clip" : name === "03-measure.mp4" ? "Measuring and finished-cabinet clip" : "Cabinet opening clip"}<input data-full-clip="${name}" type="file" accept="video/mp4"></label>`).join("");
      $("#full-film-imports").querySelectorAll("input").forEach(input => {
        input.onchange = async () => {
          const file = input.files[0]; if (!file) return;
          input.disabled = true;
          try {
            $("#full-film-message").textContent = "Importing the downloaded source clip on this computer…";
            const token = await uploadMedia("video", file);
            await api("cinematic40/import", {clip:input.dataset.fullClip, token});
            await refreshFullFilm();
          } catch(error) { $("#full-film-message").textContent = error.message; input.disabled = false; }
        };
      });
    }
  } catch(error) { $("#full-film-message").textContent = error.message; }
}
$("#generate-full-film").onclick = async () => {
  $("#generate-full-film").disabled = true;
  try {
    const base = topicList().find(item => item.day === 1);
    const job = await api("jobs", {topic:{...base, title:fullFilmState.title,
      script:fullFilmState.script, visualMode:"cinematic40", shots:fullFilmState.stages.map(stage => stage.name)}});
    activeJobId = job.id;
    $("#full-film-message").textContent = "Rendering the complete film. Follow its progress in the player below.";
    await refreshProduction();
  } catch(error) { $("#full-film-message").textContent = error.message; }
  finally { $("#generate-full-film").disabled = !fullFilmState?.ready; }
};
refreshFullFilm();
setInterval(refreshFullFilm, 10000);
