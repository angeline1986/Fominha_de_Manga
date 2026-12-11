import { applySensitivity, getSensitivityProposal } from "/_app/api/comparison.js";
import { confirmMessage } from "/_shared/messages/messages.js";
import { createFinalReviewView } from "/texto_off/laboratorio/final_review_view.js";

export function connectSensitivityApply(element, context, current, status) {
  const applyButton = element.querySelector("[data-sensitivity-apply]");
  let selected = null, reviewView = null, busy = false, disposed = false, sequence = 0;

  function clear() {
    sequence++;
    selected = null;
    applyButton.hidden = true;
    const button = element.querySelector("[data-sensitivity-select]");
    if (button) { button.textContent = "Selecionar"; button.setAttribute("aria-pressed", "false"); }
    reviewView?.dispose(); reviewView = null;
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
    status.textContent = "Conferindo o Consolidado Final…";
    try {
      const proposal = await getSensitivityProposal(item);
      if (disposed || currentSequence !== sequence) return;
      if (proposal.same_as_current) {
        status.textContent = "Esta imagem já está no Consolidado Final.";
        return;
      }
      await review(proposal, item, button, currentSequence);
    } catch (error) {
      if (!disposed && currentSequence === sequence) status.textContent = error.message;
    } finally {
      busy = false; button.disabled = false;
    }
  }

  function review(proposal, item, button, currentSequence) {
    return new Promise((resolve) => {
      const view = createFinalReviewView();
      reviewView = view;
      view.dialog.querySelector("h2").textContent = "Comparar Sensibilizado com Consolidado Final";
      view.dialog.querySelector(".lab-final-review-grid figure:last-child figcaption").textContent = "SENSIBILIZADO";
      view.page.textContent = `Cap. ${item.chapter} · ${item.page} · ${item.sensitivity.replace(".", ",")}%`;
      view.status.textContent = "Carregando as duas páginas…";
      view.select.disabled = true;
      let loaded = 0;
      for (const [image, url] of [[view.current, proposal.current_image_url],
                                  [view.candidate, proposal.candidate_image_url]]) {
        image.onload = () => {
          if (reviewView !== view || currentSequence !== sequence) return;
          loaded++;
          if (loaded === 2) {
            view.status.textContent = "Compare a página inteira antes de selecionar.";
            view.select.disabled = false;
          }
        };
        image.onerror = () => {
          view.select.disabled = true;
          view.status.textContent = "Prévia indisponível ou desatualizada. Selecione novamente.";
        };
        image.src = url;
      }
      view.select.addEventListener("click", () => {
        if (loaded !== 2 || currentSequence !== sequence || disposed) return;
        selected = { proposal, item };
        applyButton.hidden = false;
        button.textContent = "Selecionado";
        button.setAttribute("aria-pressed", "true");
        status.textContent = `Selecionado para o Consolidado Final · ${item.sensitivity.replace(".", ",")}%.`;
        view.dialog.close();
      });
      for (const control of [view.close, view.cancel]) {
        control.addEventListener("click", () => view.dialog.close());
      }
      view.dialog.addEventListener("close", () => {
        if (reviewView === view) reviewView = null;
        view.dispose(); resolve();
      }, { once: true });
      view.dialog.showModal();
    });
  }

  async function apply() {
    const choice = selected;
    if (!choice || busy || disposed) return;
    busy = true; applyButton.disabled = true;
    try {
      const fresh = await getSensitivityProposal(choice.item);
      if (selected !== choice || fresh.version !== choice.proposal.version) {
        throw new Error("O resultado ou o Consolidado Final mudou. Selecione novamente.");
      }
      const confirmed = await confirmMessage({ title: "Aplicar no Consolidado Final",
        message: `Substituir a página inteira ${choice.item.page} (Cap. ${choice.item.chapter}) pelo Sensibilizado de ${choice.item.sensitivity.replace(".", ",")}%? A versão anterior será arquivada.`,
        confirmText: "Aplicar imagem" });
      if (!confirmed || selected !== choice || disposed) return;
      status.textContent = "Aplicando e preservando a versão anterior…";
      await applySensitivity({ ...choice.item, version: choice.proposal.version, confirmed: true });
      if (selected !== choice || disposed) return;
      clear();
      status.textContent = "Sensibilizado aplicado ao Consolidado Final.";
    } catch (error) {
      if (selected === choice && !disposed) {
        clear(); status.textContent = error.message;
      }
    } finally {
      busy = false; applyButton.disabled = false;
    }
  }

  function onClick(event) {
    const selectButton = event.target.closest?.("[data-sensitivity-select]");
    if (selectButton) void select(selectButton);
  }
  element.addEventListener("click", onClick);
  applyButton.addEventListener("click", apply);
  return { clear, dispose() {
    disposed = true; clear();
    element.removeEventListener("click", onClick);
    applyButton.removeEventListener("click", apply);
  } };
}
