import { applySensitivity, getSensitivityProposal } from "/_app/api/comparison.js";
import { confirmMessage } from "/_shared/messages/messages.js";

export function connectSensitivityApply(element, panel, context, current, status, revealPanel) {
  const applyButton = panel.querySelector("[data-sensitivity-apply]");
  const note = panel.querySelector("[data-sensitivity-selection]");
  let selected = null, busy = false, disposed = false, sequence = 0;

  function message(value) {
    note.textContent = value;
    note.hidden = !value;
  }

  function clear() {
    sequence++;
    selected = null;
    applyButton.hidden = true;
    message("");
    const button = element.querySelector("[data-sensitivity-select]");
    if (button) { button.textContent = "Selecionar"; button.setAttribute("aria-pressed", "false"); }
  }

  function identity() {
    const { page, percent } = current();
    if (!page || !Number.isFinite(percent) || percent === 1) return null;
    return { provider: context.provider, manga: context.manga, chapter: String(context.chapter),
      page: page.name, comparison_version: page.version, sensitivity: String(percent) };
  }

  async function select(button) {
    if (busy || disposed) return;
    const item = identity();
    if (!item) return;
    if (selected) { clear(); status.textContent = "Seleção removida."; return; }
    const currentSequence = ++sequence;
    busy = true; button.disabled = true;
    revealPanel();
    message("Conferindo o destino no Consolidado Final…");
    status.textContent = "Conferindo o Consolidado Final…";
    try {
      const proposal = await getSensitivityProposal(item);
      if (disposed || currentSequence !== sequence) return;
      if (proposal.same_as_current) {
        message("Esta imagem já está no Consolidado Final.");
        status.textContent = "Esta imagem já está no Consolidado Final.";
        return;
      }
      if (!proposal.version || !proposal.current_sha256 || !proposal.candidate_sha256) {
        throw new Error("Proposta incompleta. Selecione novamente.");
      }
      selected = { proposal, item };
      button.textContent = "Selecionado";
      button.setAttribute("aria-pressed", "true");
      applyButton.hidden = false;
      const label = item.sensitivity.replace(".", ",");
      message(`Sensibilizado ${label}% selecionado · Cap. ${item.chapter} · ${item.page}. A versão anterior será preservada.`);
      status.textContent = `Selecionado para o Consolidado Final · ${label}%.`;
    } catch (error) {
      if (!disposed && currentSequence === sequence) {
        message(`Não foi possível selecionar: ${error.message}`);
        status.textContent = error.message;
      }
    } finally {
      busy = false; button.disabled = false;
    }
  }

  async function apply() {
    const choice = selected;
    if (!choice || busy || disposed) return;
    busy = true; applyButton.disabled = true;
    try {
      message("Conferindo se a versão final ainda é a mesma…");
      const fresh = await getSensitivityProposal(choice.item);
      if (selected !== choice || disposed) return;
      if (fresh.version !== choice.proposal.version || fresh.current_sha256 !== choice.proposal.current_sha256
          || fresh.candidate_sha256 !== choice.proposal.candidate_sha256) {
        throw new Error("O resultado ou o Consolidado Final mudou. Selecione novamente.");
      }
      const confirmed = await confirmMessage({ title: "Aplicar no Consolidado Final",
        message: `Substituir a página inteira ${choice.item.page} (Cap. ${choice.item.chapter}) pelo Sensibilizado de ${choice.item.sensitivity.replace(".", ",")}%? A versão anterior será arquivada.`,
        confirmText: "Aplicar imagem" });
      if (!confirmed || selected !== choice || disposed) {
        if (selected === choice) message("Sensibilizado selecionado para o Consolidado Final.");
        return;
      }
      message("Aplicando e preservando a versão anterior…");
      await applySensitivity({ ...choice.item, version: choice.proposal.version, confirmed: true });
      if (selected !== choice || disposed) return;
      clear();
      const result = `Sensibilizado aplicado ao Consolidado Final · Cap. ${choice.item.chapter} · ${choice.item.page}.`;
      message(result);
      status.textContent = result;
    } catch (error) {
      if (selected === choice && !disposed) {
        clear();
        message(`Não foi possível aplicar: ${error.message}`);
        status.textContent = error.message;
      }
    } finally {
      busy = false; applyButton.disabled = false;
    }
  }

  function onClick(event) {
    const button = event.target.closest?.("[data-sensitivity-select]");
    if (button) void select(button);
  }
  element.addEventListener("click", onClick);
  applyButton.addEventListener("click", apply);
  return { clear, dispose() {
    disposed = true; clear();
    element.removeEventListener("click", onClick);
    applyButton.removeEventListener("click", apply);
  } };
}
