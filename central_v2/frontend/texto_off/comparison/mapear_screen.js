import { bindFocusMode } from "/_shared/focus_mode/focus_mode.js";
import { iconMarkup } from "/_shared/icons/icons.js";
import { mergedLevel3ImageUrl } from "/_app/api/textoff.js";
import { createPageList } from "/texto_off/comparison/page_list.js";
import { createSlider } from "/texto_off/comparison/slider.js";
import { clampZoom, INITIAL_ZOOM } from "/texto_off/comparison/model.js";
import { createMapearOverlay } from "/texto_off/comparison/mapear_overlay.js";
import { createMappedSensitivity } from "/texto_off/comparison/mapped_sensitivity.js";
import { pageNavigationMarkup, createPageNavigation } from "/texto_off/comparison/page_navigation.js";

export function createMapearComparisonScreen(context, onBack) {
  const element = document.createElement("section");
  element.className = "comparison-screen focus-mode-root mapear-comparison-screen";
  element.setAttribute("aria-label", "Mapear: balões identificados");
  element.innerHTML = `<header class="comparison-page-heading">MAPEAR · BALÕES IDENTIFICADOS</header>
    <div class="comparison-workspace">
      <aside class="comparison-sidebar">
        <div class="comparison-sidebar-heading"><h2>Páginas</h2></div>
        ${pageNavigationMarkup(true)}
        <div class="comparison-page-list" data-pages role="listbox" aria-label="Páginas com balões mapeados"></div>
        <div class="comparison-pagination" data-pagination></div>
      </aside>
      <main class="comparison-canvas-panel">
        <header class="comparison-canvas-toolbar">
          <div class="comparison-canvas-title"><strong>Mapear — Balões identificados</strong><span data-summary></span></div>
          <div class="comparison-canvas-controls"><div class="zoom-control comparison-zoom" aria-label="Controles de zoom">
            <button type="button" data-zoom="-" aria-label="Diminuir zoom">−</button>
            <output data-zoom-value aria-live="polite">40%</output>
            <button type="button" data-zoom="+" aria-label="Aumentar zoom">+</button>
            <button type="button" data-zoom="one" aria-label="Visualizar em escala 1 para 1">1:1</button>
          </div><button type="button" class="btn comparison-focus-toggle" data-focus-toggle aria-label="Modo Foco" aria-pressed="false">${iconMarkup("focus-exit")} Foco</button>
            <button type="button" class="btn comparison-panel-toggle" data-panel-toggle aria-controls="mapear-candidate-panel" aria-expanded="false" aria-pressed="false">Painel</button></div>
        </header>
        <div class="comparison-canvas-viewport"><div class="comparison-state" data-state role="status" aria-live="polite">Carregando páginas do Mapear…</div><div data-viewport></div></div>
        <footer class="comparison-canvas-footer"><span>Zoom e rolagem sincronizados</span>
          <div class="comparison-focus-navigation" aria-label="Navegação entre páginas">
            <button type="button" data-prev aria-label="Página anterior">${iconMarkup("back")}</button>
            <output data-focus-count></output>
            <button type="button" data-next aria-label="Próxima página">${iconMarkup("next")}</button>
          </div><span>Atalho de foco: F</span></footer>
      </main>
      <aside class="comparison-residue-panel mapear-candidate-panel" id="mapear-candidate-panel" aria-label="Balões identificados na página" aria-hidden="true" inert>
        <header class="comparison-residue-heading"><h2>Balões identificados na página</h2>
          <button class="btn comparison-residue-close" type="button" data-panel-close aria-label="Fechar painel">${iconMarkup("close")}</button></header>
        <section class="comparison-residue-layers"><header><h3>Candidatos desta página</h3><output data-candidate-count>0</output></header>
          <div class="mapear-candidate-list" data-candidates></div></section>
      </aside>
    </div>`;
  const query = (selector) => element.querySelector(selector);
  const pages = (context.mapearPages || []).filter((page) => page?.source && page.candidates?.length)
    .map((page) => ({ ...page, name: page.source }));
  const state = query("[data-state]"), viewport = query("[data-viewport]");
  const layer = document.createElement("div");
  layer.className = "mapear-candidate-overlay comparison-after-overlay";
  const candidateList = query("[data-candidates]");
  const mapped = createMappedSensitivity({ provider: context.provider, manga: context.manga,
    chapter: String(context.chapter) });
  const candidates = createMapearOverlay(layer, candidateList, (candidate) => {
    const chosen = pages[index].candidates[candidate];
    mapped.setSelection({ origin: chosen.candidate_type === "transparent_balloon" ? "transparent" : "mapear",
      source: pages[index].source,
      candidate: String(chosen.suggestion_id ?? chosen.report_index) });
  });
  const workspace = query(".comparison-workspace"), panel = query(".mapear-candidate-panel");
  panel.append(mapped.element);
  const panelButton = query("[data-panel-toggle]");
  const stylesheet = document.createElement("link");
  stylesheet.rel = "stylesheet"; stylesheet.href = "/texto_off/comparison/mapear_overlay.css";
  element.append(stylesheet);
  let index = 0, activeIndex = null, zoom = context.viewState?.zoom ?? INITIAL_ZOOM;
  const slider = createSlider(viewport, (next, error) => {
    state.hidden = next === "ready";
    if (next === "error") { activeIndex = null; state.textContent = error; }
    if (next === "ready") {
      const metrics = slider.getImageMetrics();
      candidates.render(pages[index]?.candidates, metrics.naturalWidth, metrics.naturalHeight);
    }
    element.querySelectorAll("[data-zoom]").forEach((button) => { button.disabled = next !== "ready"; });
  }, "mapear");
  slider.mountAfterOverlay(layer);
  const pageList = createPageList({ list: query("[data-pages]"), search: query("[data-search]"),
    paginationRoot: query("[data-pagination]"), onSelect: selectPage,
    onPreview: () => {}, onPreviewPosition: () => {} });
  const focusDispose = bindFocusMode(element, { button: query("[data-focus-toggle]"), active: context.viewState?.focus });
  const navigation = createPageNavigation(element, { chapter: context.chapter,
    chapters: context.availableChapters, onChapterChange: context.onChapterChange,
    onPageChange: selectPage });
  navigation.setPages(pages);

  function selectPage(next) {
    if (next < 0 || next >= pages.length) return;
    if (next === index && activeIndex === next) return;
    index = next;
    activeIndex = next;
    const page = pages[index];
    const url = mergedLevel3ImageUrl(context.provider, context.manga, context.chapter, page.source);
    state.textContent = "Carregando imagem analisada…"; state.hidden = false;
    candidates.clear();
    mapped.setSelection(null);
    query("[data-summary]").textContent = `${page.source} · ${index + 1} de ${pages.length} · ${page.candidates.length} balões`;
    query("[data-candidate-count]").value = String(page.candidates.length);
    query("[data-focus-count]").textContent = `${index + 1} / ${pages.length}`;
    query("[data-prev]").disabled = index === 0;
    query("[data-next]").disabled = index === pages.length - 1;
    pageList.render(pages, index);
    navigation.selectPage(index);
    slider.load([url, url]); slider.zoom(zoom / 100); updateZoom();
  }
  function updateZoom() { query("[data-zoom-value]").textContent = `${zoom}%`; }
  function setPanelOpen(open) {
    workspace.classList.toggle("has-residue-panel", open);
    panel.classList.toggle("is-open", open);
    panel.setAttribute("aria-hidden", String(!open)); panel.inert = !open;
    panelButton.setAttribute("aria-expanded", String(open));
    panelButton.setAttribute("aria-pressed", String(open));
  }
  function onClick(event) {
    const action = event.target.closest("[data-zoom]")?.dataset.zoom;
    if (action) { zoom = clampZoom(zoom, action); slider.zoom(zoom / 100); updateZoom(); }
    if (event.target.closest("[data-prev]")) selectPage(index - 1);
    if (event.target.closest("[data-next]")) selectPage(index + 1);
    if (event.target.closest("[data-panel-toggle]")) setPanelOpen(!panel.classList.contains("is-open"));
    if (event.target.closest("[data-panel-close]")) setPanelOpen(false);
  }
  function onKeyDown(event) {
    if (event.key === "Escape" && !element.classList.contains("is-focus-mode")) { event.preventDefault(); onBack(); }
    if (event.target.closest?.("input, textarea, select, [contenteditable='true']")) return;
    if (event.key === "ArrowLeft") selectPage(index - 1);
    if (event.key === "ArrowRight") selectPage(index + 1);
  }
  element.addEventListener("click", onClick); element.addEventListener("keydown", onKeyDown);

  function dispose() {
    element.removeEventListener("click", onClick); element.removeEventListener("keydown", onKeyDown);
    pageList.dispose(); candidates.dispose(); mapped.dispose(); slider.dispose(); focusDispose();
  }
  return { element, start() {
    if (pages.length) { selectPage(0); setPanelOpen(true); }
    else {
      state.textContent = "Nenhum balão mapeado disponível para este capítulo.";
      query("[data-prev]").disabled = true;
      query("[data-next]").disabled = true;
    }
  }, dispose, getViewState: () => ({ zoom, focus: element.classList.contains("is-focus-mode") }) };
}
