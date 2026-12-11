import { createComparisonLauncher } from "/texto_off/comparison/launcher.js";
import { MAPPING_FILTERS, matchesMapping } from "/texto_off/merged/mapping.js";
import { createStageFilters } from "/texto_off/merged/stage_filters.js";
import { createTable } from "/_shared/table/table.js";
import { createPagination } from "/_shared/pagination/model.js";
import { createPaginationControls, createPageSizeControl } from "/_shared/pagination/pagination.js";
import { createJobProgress } from "/_shared/progress/progress.js";
import { createMergedColumns } from "/texto_off/merged/columns.js";

const FILTERS = [
  ["all", "All"], ["pending", "Do"],
  ["processed", "Done"], ["invalid", "MERGE invál."],
];

export function createMergedView(onExecute, { title = "Texto Off — Merged", executeLabel, mode,
  description = "", onInspect, comparisonMode, comparisonScope = "",
  showExecute = true, selectionEnabled = true, pendingAcFilter = false } = {}) {
  const element = document.createElement("section");
  element.className = "auto-merge-page textoff-merged-page";
  if (mode === "overview") element.classList.add("cleaner-overview");
  if (mode === "level3") element.classList.add("cleaner-outcomes");
  element.innerHTML = `
    <header><h1${description ? ` class="textoff-page-title-hint" data-tooltip="${description}" tabindex="0" aria-description="${description}"` : ""}>${title}</h1></header>
    <div class="auto-merge-toolbar">
      <label class="auto-merge-search"><span class="visually-hidden">Buscar capítulo</span><input type="search" data-query placeholder="Cap."></label>
      <div class="auto-merge-filters" role="group" aria-label="Filtrar capítulos"></div>
      ${showExecute ? `<button class="auto-merge-execute" type="button" data-execute>${executeLabel ?? `Executar ${title.replace("Texto Off — ", "")}`}</button>` : ""}
    </div>
    <p class="auto-merge-status" role="status" aria-live="polite"></p>
    <div class="auto-merge-results"></div>
  `;
  const query = element.querySelector("[data-query]");
  const status = element.querySelector(".auto-merge-status");
  const execute = element.querySelector("[data-execute]");
  const results = element.querySelector(".auto-merge-results");
  const filters = element.querySelector(".auto-merge-filters");
  const comparison = ["overview", "level3"].includes(mode) && comparisonMode
    ? createComparisonLauncher(element, mode === "level3" ? "mapear" : "1", comparisonMode, comparisonScope) : null;
  let pagination = createPagination();
  const pageSize = createPageSizeControl((size) => { pagination = createPagination(size); draw(); });
  const selected = new Set();
  const progress = showExecute ? createJobProgress(title) : null;
  if (progress) element.querySelector(".auto-merge-toolbar").after(progress.element);
  let state = { status: "idle", chapters: [], manga: null, busy: false };
  let selectedFilter = mode === "level3" ? "map" : "pending";
  const stageFilters = mode === "overview" ? createStageFilters(filters, () => { pagination.reset(); draw(); },
    { includePendingAc: pendingAcFilter }) : null;
  if (stageFilters) filters.className = "cleaner-filter-groups";

  function matches(row) {
    if (stageFilters) return stageFilters.matches(row);
    if (mode === "level3") return matchesMapping(row, selectedFilter);
    return selectedFilter === "all"
      || (selectedFilter === "pending" && row.selectable && !row.cleaned)
      || (selectedFilter === "processed" && row.cleaned)
      || (selectedFilter === "invalid" && !row.selectable);
  }

  function drawFilters() {
    if (stageFilters) { stageFilters.draw(state.status === "loading" ? null : state.chapters); return; }
    filters.replaceChildren();
    const options = mode === "level3"
      ? MAPPING_FILTERS
      : FILTERS;
    for (const [key, label] of options) {
      const button = document.createElement("button");
      button.className = "auto-merge-filter-button";
      const count = state.chapters.filter((row) => {
        if (mode === "level3") return matchesMapping(row, key);
        if (key === "all") return true;
        if (key === "pending") return row.selectable && !row.cleaned;
        if (key === "processed") return row.cleaned;
        return !row.selectable;
      }).length;
      button.type = "button";
      button.textContent = `${key === "all" && mode === "level3" ? "All" : label} (${count})`;
      button.classList.toggle("active", key === selectedFilter);
      button.setAttribute("aria-pressed", String(key === selectedFilter));
      button.addEventListener("click", () => { selectedFilter = key; pagination.reset(); draw(); });
      filters.append(button);
    }
  }

  function draw() {
    results.replaceChildren();
    element.setAttribute("aria-busy", String(state.status === "loading"));
    element.classList.toggle("cleaner-is-loading", mode === "overview" && state.status === "loading");
    if (state.status === "idle") status.textContent = "Selecione uma obra para consultar os MERGEs oficiais.";
    else if (state.status === "loading") status.textContent = `Consultando ${state.manga}…`;
    else if (state.status === "error") status.textContent = state.error;
    else status.textContent = "";
    status.hidden = state.status === "ready";
    drawFilters();
    if (mode === "overview" && state.status === "loading") {
      const placeholder = document.createElement("div");
      placeholder.className = "cleaner-loading-placeholder";
      placeholder.setAttribute("aria-hidden", "true");
      results.append(placeholder);
      if (execute) execute.disabled = true;
      return;
    }
    const term = query.value.trim().toLocaleLowerCase("pt-BR");
    const rows = state.chapters.filter((row) => row.chapter.toLocaleLowerCase("pt-BR").includes(term) && matches(row));
    const selection = pagination.select(rows);
    const pageChapters = selection.rows.map((row) => row.chapter);
    const columns = createMergedColumns({
      rows: selection.rows, selected, pageChapters,
      mode,
      selectionEnabled,
      onInspect,
      onSelect: (chapter, checked) => { checked ? selected.add(chapter) : selected.delete(chapter); draw(); },
      onSelectPage: (checked) => {
        selection.rows.filter((row) => row.selectable).forEach((row) => checked ? selected.add(row.chapter) : selected.delete(row.chapter));
        draw();
      },
    });
    if (comparison) { comparison.setChapters(state.chapters); columns.push(comparison.column); }
    results.append(createTable(columns, selection.rows, `Capítulos para ${title}`, {
      emptyMessage: state.status === "ready" ? "Nenhum capítulo corresponde ao filtro." : "",
    }));
    results.append(createPaginationControls(selection, (delta) => { pagination.move(delta); draw(); }, { leading: pageSize.element }));
    if (execute) execute.disabled = state.busy || selected.size === 0;
  }

  function resetAndDraw() { pagination.reset(); draw(); }
  function handleExecute() { onExecute?.([...selected]); }
  query.addEventListener("input", resetAndDraw);
  execute?.addEventListener("click", handleExecute);
  return {
    element,
    update(next) {
      if (state.provider !== next.provider || state.manga !== next.manga) {
        stageFilters?.reset();
        query.value = ""; selectedFilter = mode === "level3" ? "map" : "pending"; selected.clear(); pagination.reset();
      }
      state = { ...next, busy: state.busy };
      draw();
    },
    setExecution(job) { state.busy = Boolean(job.busy); progress?.update(job); draw(); },
    clearSelection() { selected.clear(); draw(); },
    inspect(chapter) {
      const row = state.chapters.find((item) => item.chapter === String(chapter));
      if (row) onInspect?.(row);
    },
    dispose() {
      comparison?.dispose();
      query.removeEventListener("input", resetAndDraw);
      execute?.removeEventListener("click", handleExecute);
    },
  };
}
