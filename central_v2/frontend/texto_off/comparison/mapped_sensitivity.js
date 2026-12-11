import { applyMappedSensitivity, getMappedSensitivityProposal } from "/_app/api/comparison.js";

/** Per-balloon review; no stage or final image changes before the Apply click. */
export function createMappedSensitivity(context) {
  const root = document.createElement("section");
  root.className = "mapped-sensitivity";
  root.hidden = true;
  root.innerHTML = `<header><strong>Área sensibilizada</strong><button type="button" class="btn mapped-sensitivity-close" data-mapped-close aria-label="Fechar prévia">Fechar</button></header>
    <p data-identity></p>
    <label>Sensibilidade <input type="range" data-percent min="0.5" max="20" step="0.5" value="1"><output data-value>1%</output></label>
    <p data-status role="status" aria-live="polite"></p>
    <div class="mapped-sensitivity-images"><figure><figcaption>ATUAL</figcaption><img data-current alt="Balão atual"></figure>
      <figure><figcaption>SENSIBILIZADO</figcaption><img data-candidate alt="Balão sensibilizado"></figure></div>
    <button type="button" class="btn mapped-sensitivity-apply" data-apply hidden>Aplicar no Consolidado Final</button>`;
  const query = (selector) => root.querySelector(selector);
  const input = query("[data-percent]"), value = query("[data-value]");
  const status = query("[data-status]"), apply = query("[data-apply]");
  const before = query("[data-current]"), after = query("[data-candidate]");
  let selected = null, proposal = null, serial = 0, busy = false, disposed = false;

  function reset() {
    serial++;
    proposal = null;
    apply.hidden = true;
    before.removeAttribute("src");
    after.removeAttribute("src");
  }

  async function preview() {
    reset();
    if (!selected || disposed) return;
    const request = serial;
    const identity = { ...context, ...selected, sensitivity: String(Number(input.value)) };
    status.textContent = "Gerando prévia do balão…";
    try {
      const result = await getMappedSensitivityProposal(identity);
      if (disposed || request !== serial) return;
      proposal = result;
      let loaded = 0;
      for (const [image, url] of [[before, result.current_image_url], [after, result.candidate_image_url]]) {
        image.onload = () => {
          if (disposed || request !== serial || ++loaded !== 2) return;
          if (result.same_as_current) status.textContent = "Nenhuma diferença nesta área.";
          else if (!result.can_apply) status.textContent = "Prévia disponível; Consolidado Final ainda indisponível.";
          else {
            status.textContent = "Confira todo o recorte antes de aplicar.";
            apply.hidden = false;
          }
        };
        image.onerror = () => { if (request === serial) status.textContent = "Prévia indisponível."; };
        image.src = url;
      }
    } catch (error) {
      if (request === serial && !disposed) status.textContent = error.message;
    }
  }

  function setSelection(selection) {
    reset();
    selected = selection;
    root.hidden = !selection;
    if (!selection) return;
    input.value = "1";
    value.textContent = "1%";
    query("[data-identity]").textContent = `${selection.source} · balão ${selection.candidate}`;
    void preview();
  }

  async function applySelection() {
    const choice = selected, chosen = proposal;
    if (!choice || !chosen || busy || disposed) return;
    busy = true; apply.disabled = true;
    status.textContent = "Conferindo versão do Consolidado Final…";
    try {
      const identity = { ...context, ...choice, sensitivity: String(Number(input.value)) };
      const latest = await getMappedSensitivityProposal(identity);
      if (disposed || selected !== choice || proposal !== chosen) return;
      if (latest.version !== chosen.version) throw new Error("Resultado mudou. Gere a prévia novamente.");
      status.textContent = "Aplicando somente a área mapeada…";
      await applyMappedSensitivity({ ...identity, version: chosen.version, confirmed: true });
      if (disposed || selected !== choice) return;
      reset();
      status.textContent = "Balão aplicado ao Consolidado Final; versão anterior preservada.";
    } catch (error) {
      if (!disposed && selected === choice) {
        apply.hidden = true;
        status.textContent = error.message;
      }
    } finally {
      busy = false; apply.disabled = false;
    }
  }

  function onInput() { value.textContent = `${input.value.replace(".", ",")}%`; reset(); }
  function onChange() { void preview(); }
  function onClose() { setSelection(null); }
  input.addEventListener("input", onInput);
  input.addEventListener("change", onChange);
  query("[data-mapped-close]").addEventListener("click", onClose);
  apply.addEventListener("click", applySelection);
  return { element: root, setSelection, dispose() {
    disposed = true; reset();
    input.removeEventListener("input", onInput);
    input.removeEventListener("change", onChange);
    query("[data-mapped-close]").removeEventListener("click", onClose);
    apply.removeEventListener("click", applySelection);
  } };
}
