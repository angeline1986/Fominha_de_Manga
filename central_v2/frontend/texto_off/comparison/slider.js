import { comparisonModeConfig, TRIPTYCH_PANEL_GAP } from "/texto_off/comparison/model.js";

export function createSlider(viewport, onState, comparisonMode) {
  const mode = comparisonModeConfig(comparisonMode);
  const panelsConfig = mode.panels;
  const stage = document.createElement("div");
  stage.className = "comparison-stage";
  const frame = document.createElement("div");
  frame.className = `comparison-frame comparison-${mode.layout}`;
  frame.innerHTML = panelsConfig.map(([key, label]) => `<figure class="comparison-image-panel" data-stage="${key}">
    <figcaption><strong>${label}</strong><small data-stage-status></small></figcaption>
    <div class="comparison-image-holder"></div></figure>`).join("");
  stage.append(frame); viewport.append(stage);
  const panels = [...frame.querySelectorAll(".comparison-image-panel")];
  const holders = panels.map((panel) => panel.querySelector(".comparison-image-holder"));
  let images = [], zoom = 0.4, width = 0, height = 0, ready = false, revision = 0, disposed = false;
  let sensitivityPanel = null, sensitivityRevision = 0;
  let overlay = null, interactionMode = "normal";
  let view = "dual", rulers = false;
  let visiblePanels = new Set(panelsConfig.map(([key]) => key));

  function layout() {
    if (!ready) return;
    const imageWidth = width * zoom, imageHeight = height * zoom;
    frame.style.setProperty("--comparison-image-width", `${imageWidth}px`);
    frame.style.setProperty("--comparison-panel-gap", `${TRIPTYCH_PANEL_GAP}px`);
    const count = mode.layout === "quad" ? visiblePanels.size : view === "dual" ? panels.length : 1;
    frame.style.width = `${imageWidth * count + TRIPTYCH_PANEL_GAP * (count - 1)}px`;
    frame.style.height = `${imageHeight + 44}px`;
    frame.style.gridTemplateColumns = `repeat(${count}, var(--comparison-image-width))`;
    frame.style.setProperty("--comparison-ruler-step", `${100 * zoom}px`);
    panels.forEach((panel, index) => {
      panel.hidden = mode.layout === "quad" ? !visiblePanels.has(panelsConfig[index][0])
        : view !== "dual" && index !== (view === "before" ? 0 : 1);
      panel.style.width = `${imageWidth}px`; panel.style.height = `${imageHeight + 44}px`;
    });
    frame.classList.toggle("has-rulers", rulers);
  }
  function clearImages() {
    clearSensitivity();
    images.forEach((image) => { if (image) { image.removeAttribute("src"); image.remove(); } });
    holders.forEach((holder) => holder.replaceChildren());
    images = [];
  }
  function clearSensitivity() {
    sensitivityRevision++;
    if (!sensitivityPanel) return;
    sensitivityPanel.remove(); sensitivityPanel = null;
    panels.pop(); holders.pop();
    layout();
  }
  function mountOverlay() {
    if (!overlay || !ready) return;
    holders[mode.catalogPanelIndex].append(overlay);
  }
  return {
    async load(urls, status = "") {
      const id = ++revision;
      const canvas = viewport.closest?.(".comparison-canvas-viewport");
      ready = false; frame.hidden = true; onState("loading"); clearImages();
      images = urls.map((url) => url ? new Image() : null);
      const batch = images;
      batch.forEach((image, index) => {
        if (!image) return;
        image.alt = `Imagem ${panelsConfig[index][1]}`;
        image.draggable = false;
        image.src = urls[index];
      });
      try {
        if (batch.length !== panels.length || !batch[0]
            || batch.some((image, index) => !image && panelsConfig[index][0] !== "final")) {
          throw new Error(`A comparação exige ${panels.length} estágios.`);
        }
        await Promise.all(batch.filter(Boolean).map((image) => image.decode()));
        if (disposed || revision !== id) return;
        if (!batch[0].naturalWidth || batch.filter(Boolean).some((image) => image.naturalWidth !== batch[0].naturalWidth
            || image.naturalHeight !== batch[0].naturalHeight)) {
          throw new Error("As imagens têm dimensões diferentes. A comparação foi bloqueada para evitar desalinhamento.");
        }
        width = batch[0].naturalWidth; height = batch[0].naturalHeight;
        batch.forEach((image, index) => {
          if (image) {
            image.className = "comparison-image";
            holders[index].replaceChildren(image);
          } else {
            const placeholder = document.createElement("div");
            placeholder.className = "comparison-image-unavailable";
            placeholder.textContent = "Consolidado Final ainda não disponível para este capítulo.";
            holders[index].replaceChildren(placeholder);
          }
        });
        const statusIndex = panelsConfig.findIndex(([key]) => key === "level2");
        panels[statusIndex < 0 ? panels.length - 1 : statusIndex]
          .querySelector("[data-stage-status]").textContent = status;
        ready = true; layout(); mountOverlay(); frame.hidden = false;
        if (canvas) { canvas.scrollTop = 0; canvas.scrollLeft = 0; }
        onState("ready");
      } catch (error) {
        if (!disposed && revision === id) onState("error", error.message.includes("dimensões")
          ? error.message : `Não foi possível carregar as ${panels.length} imagens. Tente novamente.`);
      }
    },
    zoom(value) { zoom = Math.max(0.2, Math.min(2, value)); layout(); return zoom; },
    async setSensitivity(url, label) {
      if (!["level1", "check"].includes(comparisonMode)) return;
      clearSensitivity();
      if (!url || !ready) return;
      const request = sensitivityRevision;
      const image = new Image();
      image.alt = `Imagem Sensibilizado ${label}`;
      image.draggable = false; image.src = url;
      try {
        await image.decode();
        if (disposed || request !== sensitivityRevision) return;
        if (image.naturalWidth !== width || image.naturalHeight !== height) {
          throw new Error("A prévia sensibilizada tem dimensões diferentes da imagem original.");
        }
        const panel = document.createElement("figure");
        panel.className = "comparison-image-panel comparison-sensitivity-panel";
        panel.innerHTML = `<figcaption><strong>SENSIBILIZADO</strong><small>${label}</small>
          <button type="button" class="btn comparison-sensitivity-select" data-sensitivity-select>Selecionar</button></figcaption>
          <div class="comparison-image-holder"></div>`;
        image.className = "comparison-image";
        const holder = panel.querySelector(".comparison-image-holder");
        holder.replaceChildren(image);
        frame.append(panel); sensitivityPanel = panel;
        panels.push(panel); holders.push(holder); layout();
      } catch (error) {
        if (request === sensitivityRevision && !disposed) {
          throw new Error("Não foi possível gerar a prévia sensibilizada.");
        }
      }
    },
    clearSensitivity,
    setView(value) {
      if (!["dual", "before", "after"].includes(value) || panels.length !== 2) return;
      view = value; layout();
    },
    setVisiblePanels(keys) {
      if (mode.layout !== "quad") return;
      const next = new Set(keys);
      if (next.size < 2 || [...next].some((key) => !panelsConfig.some(([panel]) => panel === key))) return;
      visiblePanels = next; layout();
    },
    setRulers(value) { rulers = Boolean(value); layout(); },
    getZoom() { return zoom; },
    getImageMetrics() { return { naturalWidth: width, naturalHeight: height, zoom, mode: comparisonMode }; },
    mountAfterOverlay(element) { overlay?.remove(); overlay = element; element.classList.add("comparison-after-overlay"); mountOverlay(); },
    setInteractionMode(nextMode) {
      if (!["normal", "residue-selection"].includes(nextMode)) throw new TypeError("Modo de interação inválido.");
      interactionMode = nextMode;
      frame.classList.toggle("is-residue-selection", interactionMode === "residue-selection");
    },
    dispose() { disposed = true; revision++; clearImages(); stage.remove(); overlay = null; },
  };
}
