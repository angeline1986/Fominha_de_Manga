import { validationImageUrl } from "/_app/api/image_validation.js";
import { iconMarkup } from "/_shared/icons/icons.js";
import { bindFocusMode } from "/_shared/focus_mode/focus_mode.js";

export function createValidationViewer({ onBack, onApply, onApplyGroup, matching }) {
  const element = document.createElement("section");
  element.className = "image-validation image-validation-viewer";
  let zoom = 100;
  let disposeFocus = null;

  function update(row, context) {
    const focused = element.classList.contains("is-focus-mode");
    disposeFocus?.();
    element.replaceChildren();
    const heading = document.createElement("header");
    heading.className = "image-validation-viewer-section";
    const sectionName = document.createElement("span");
    sectionName.textContent = "VALIDAR IMAGENS";
    const back = document.createElement("button");
    back.className = "btn";
    back.type = "button";
    back.innerHTML = `${iconMarkup("back")} Voltar à tabela`;
    back.addEventListener("click", onBack);
    heading.append(sectionName, back);
    const workspace = document.createElement("div");
    workspace.className = "image-validation-workspace";
    const toolbar = document.createElement("header");
    toolbar.className = "image-validation-viewer-toolbar";
    const title = document.createElement("div");
    title.className = "image-validation-viewer-title";
    const name = document.createElement("h1");
    name.textContent = "Validar Imagens — Revisão";
    const summary = document.createElement("span");
    summary.textContent = row.images.length === 1
      ? `Cap. ${row.chapter} · ${row.images[0].file} · 1 de 1 divergência`
      : `Cap. ${row.chapter} · ${row.images.length} páginas divergentes`;
    title.append(name, summary);
    const controls = document.createElement("div");
    controls.className = "image-validation-zoom";
    controls.setAttribute("aria-label", "Controles de zoom");
    const zoomText = document.createElement("output");
    zoomText.textContent = `${zoom}%`;
    function setZoom(value) {
      zoom = Math.min(150, Math.max(50, value));
      zoomText.textContent = `${zoom}%`;
      element.querySelectorAll(".image-validation-stage img").forEach((img) => {
        img.style.width = `${zoom}%`;
      });
    }
    for (const [symbol, change, name] of [["−", -10, "Diminuir zoom"], ["+", 10, "Aumentar zoom"]]) {
      const button = document.createElement("button");
      button.className = "btn";
      button.type = "button";
      button.textContent = symbol;
      button.setAttribute("aria-label", name);
      button.addEventListener("click", () => setZoom(zoom + change));
      if (change < 0) controls.append(button, zoomText);
      else controls.append(button);
    }
    const resetZoom = document.createElement("button");
    resetZoom.className = "btn image-validation-zoom-reset";
    resetZoom.type = "button";
    resetZoom.textContent = "1:1";
    resetZoom.setAttribute("aria-label", "Restaurar escala de visualização em 100%");
    resetZoom.addEventListener("click", () => setZoom(100));
    controls.append(resetZoom);
    const toolbarControls = document.createElement("div");
    toolbarControls.className = "image-validation-viewer-controls";
    const focus = document.createElement("button");
    focus.className = "btn image-validation-focus";
    focus.type = "button";
    focus.innerHTML = `${iconMarkup("focus-exit")} Foco`;
    focus.setAttribute("aria-label", "Modo Foco");
    focus.setAttribute("aria-pressed", "false");
    toolbarControls.append(controls, focus);
    toolbar.append(title, toolbarControls);
    workspace.append(toolbar);
    element.append(heading, workspace);
    disposeFocus = bindFocusMode(element, { button: focus, active: focused });

    for (const image of row.images) {
      const copies = matching(row.chapter, image);
      const proposedHeight = Math.max(1, Math.round(image.height * row.dominant_width / image.width));
      const section = document.createElement("article");
      section.className = "image-validation-divergence";
      const info = document.createElement("div");
      info.className = "image-validation-divergence-title";
      const filename = document.createElement("strong");
      filename.textContent = image.file;
      const difference = document.createElement("span");
      difference.textContent = `${image.difference_percent.toLocaleString("pt-BR")}% fora da largura dominante`;
      info.append(filename, difference);
      const comparison = document.createElement("div");
      comparison.className = "image-validation-compare";
      for (const [kind, label, dimensions] of [
        ["original", "ORIGINAL", `${image.width} × ${image.height} px`],
        ["proposed", "SOLUÇÃO PROPOSTA", `${row.dominant_width} × ${proposedHeight} px`],
      ]) {
        const card = document.createElement("div");
        card.className = "image-validation-card";
        const cardHead = document.createElement("div");
        cardHead.className = "image-validation-card-head";
        const strong = document.createElement("strong");
        strong.textContent = label;
        const size = document.createElement("span");
        size.textContent = dimensions;
        cardHead.append(strong, size);
        const stage = document.createElement("div");
        stage.className = "image-validation-stage";
        const imageElement = document.createElement("img");
        imageElement.alt = `${label.toLocaleLowerCase("pt-BR")} de ${image.file}`;
        imageElement.src = validationImageUrl(context.provider, context.manga, row.chapter, image.file, kind);
        imageElement.style.width = `${zoom}%`;
        stage.append(imageElement);
        card.append(cardHead, stage);
        comparison.append(card);
      }
      section.append(info, comparison);
      if (image.width < 300) {
        const warning = document.createElement("p");
        warning.className = "image-validation-warning";
        warning.textContent = "A ampliação corrige a largura, mas não recupera os detalhes perdidos na imagem de baixa resolução.";
        section.append(warning);
      }
      const actions = document.createElement("div");
      actions.className = "image-validation-actions";
      const note = document.createElement("span");
      note.textContent = "O original será preservado com o sufixo _old.";
      const apply = document.createElement("button");
      apply.className = "btn primary";
      apply.type = "button";
      apply.textContent = "Aplicar solução proposta";
      apply.addEventListener("click", () => onApply(row.chapter, image));
      actions.append(note, apply);
      if (copies.length > 1) {
        const group = document.createElement("button");
        group.className = "btn primary";
        group.type = "button";
        group.textContent = `Aplicar às ${copies.length} cópias idênticas`;
        group.addEventListener("click", () => onApplyGroup(row.chapter, image));
        actions.append(group);
      }
      section.append(actions);
      workspace.append(section);
    }
  }

  return { element, update, dispose() { disposeFocus?.(); disposeFocus = null; } };
}
