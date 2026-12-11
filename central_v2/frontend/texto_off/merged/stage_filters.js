export const STAGES = [
  ["all", "All"], ["ac1", "AC"], ["map", "Mapear"],
  ["bubble", "Bubble"], ["check", "Check"], ["solids", "Sólidos"],
  ["glass", "Glass"], ["retouch", "Retoque"],
];
export const RETOUCH = [["degrade", "Degradê"], ["artistic", "Artístico"],
  ["soft", "Gradiente"], ["laboratory", "Laboratório"]];

export function matchesStage(row, key, treatments = []) {
  if (key === "all") return true;
  if (key === "pending-ac1") return row.stages?.ac1 !== true;
  if (key === "retouch") {
    const keys = treatments.length ? treatments : RETOUCH.map(([name]) => name);
    return keys.some((name) => row.retouch?.[name] === true);
  }
  return row.stages?.[key] === true;
}

export function createStageFilters(container, onChange, { includePendingAc = false } = {}) {
  let active = "all";
  const treatments = new Set();
  const stages = includePendingAc
    ? [STAGES[0], ["pending-ac1", "Sem AC"], ...STAGES.slice(1)] : STAGES;
  const main = document.createElement("div");
  main.className = "auto-merge-filters";
  main.setAttribute("role", "group");
  main.setAttribute("aria-label", "Filtrar por etapa realizada");
  const secondary = document.createElement("div");
  secondary.className = "auto-merge-filters cleaner-retouch-filters";
  secondary.setAttribute("role", "group");
  secondary.setAttribute("aria-label", "Tipos de retoque: seleção múltipla");
  container.replaceChildren(main, secondary);

  function button(label, pressed, action) {
    const element = document.createElement("button");
    element.type = "button";
    element.className = "auto-merge-filter-button";
    element.textContent = label;
    element.classList.toggle("active", pressed);
    element.setAttribute("aria-pressed", String(pressed));
    element.addEventListener("click", action);
    return element;
  }
  return {
    matches: (row) => matchesStage(row, active, [...treatments]),
    reset() { active = "all"; treatments.clear(); },
    draw(rows) {
      const loading = rows === null;
      main.replaceChildren();
      secondary.replaceChildren();
      for (const [key, label] of stages) {
        const count = loading ? "…" : rows.filter((row) => matchesStage(row, key)).length;
        const filterLabel = label;
        const control = button(`${filterLabel} (${count})`, active === key, () => {
          active = key; onChange();
        });
        control.disabled = loading;
        main.append(control);
      }
      secondary.hidden = active !== "retouch";
      for (const [key, label] of RETOUCH) {
        const control = button(label, treatments.has(key), () => {
          treatments.has(key) ? treatments.delete(key) : treatments.add(key);
          onChange();
        });
        control.disabled = loading;
        secondary.append(control);
      }
    },
  };
}
