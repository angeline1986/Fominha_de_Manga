import { sensitivityImageUrl } from "/_app/api/comparison.js";
import { connectSensitivityApply } from "/texto_off/comparison/sensitivity_apply.js";

export function sensitivityMarkup(mode) {
  if (mode !== "level1") return "";
  return `<label class="comparison-sensitivity" title="Prévia por página. Selecione e confirme para aplicar ao Consolidado Final.">
    <span>Sensibilidade</span>
    <input data-sensitivity type="range" min="0.5" max="20" step="0.5" value="1"
      aria-label="Tolerância de pixels não brancos no balão">
    <output data-sensitivity-value>1%</output>
    <small data-sensitivity-status role="status" aria-live="polite"></small>
  </label>
  <button type="button" class="btn comparison-sensitivity-apply" data-sensitivity-apply hidden>Aplicar no Consolidado Final</button>`;
}

export function bindSensitivity(element, slider, context) {
  if (context.comparisonMode !== "level1") return null;
  const input = element.querySelector("[data-sensitivity]");
  const value = element.querySelector("[data-sensitivity-value]");
  const status = element.querySelector("[data-sensitivity-status]");
  const perPage = new Map();
  let page = null, request = 0;
  const actions = connectSensitivityApply(element, context, () => ({ page, percent: Number(input.value) }), status);

  function label(percent) { return `${String(percent).replace(".", ",")}%`; }
  function display() {
    const percent = Number(input.value);
    value.textContent = label(percent);
    status.textContent = percent > 4 ? "Atenção: confira o desenho" : "";
    if (page) perPage.set(page.name, percent);
    request++;
    slider.clearSensitivity();
    actions.clear();
  }
  async function update() {
    display();
    const percent = Number(input.value);
    if (!page || percent === 1) return;
    const current = request;
    status.textContent = "Gerando prévia…";
    try {
      await slider.setSensitivity(sensitivityImageUrl(
        { ...context, layout: "pair" }, page, percent), label(percent));
      if (current === request) status.textContent = percent > 4 ? "Atenção: confira o desenho" : "Prévia";
    } catch (error) {
      if (current === request) status.textContent = error.message;
    }
  }
  function setPage(next) {
    page = next;
    input.value = String(perPage.get(next.name) ?? 1);
    value.textContent = label(input.value);
    status.textContent = "";
    request++;
    slider.clearSensitivity();
    actions.clear();
  }
  input.addEventListener("input", display);
  input.addEventListener("change", update);
  return {
    setPage,
    onReady() { if (page && Number(input.value) !== 1) update(); },
    dispose() { request++; input.removeEventListener("input", display); input.removeEventListener("change", update); actions.dispose(); },
  };
}
