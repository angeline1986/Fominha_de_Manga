import { iconMarkup } from "/_shared/icons/icons.js";
import { checkColor } from "/texto_off/comparison/check_palette.js";

const CHECK_STYLES = {
  residuo_balao_solido_branco: "solid", balao_transparente: "transparent",
  residuo_transparencia: "transparent",
  residuo_degrade: "degrade", residuo_gradiente: "gradient",
  balao_estilizado: "styled", outro: "other",
};
const CHECK_LABELS = { residuo_transparencia: "Transparente" };

export function renderResidueOccurrences(overlay, layers, occurrences, options,
  { readOnly = false, check = false, canSensitize = false } = {}) {
  overlay.querySelectorAll("[data-box-id], [data-live-box]").forEach((box) => box.remove());
  const rows = [];
  occurrences.forEach((item, index) => {
    const number = index + 1;
    const box = document.createElement("div");
    box.className = "comparison-residue-box"; box.dataset.boxId = item.id;
    box.style.left = `${item.box.left * 100}%`; box.style.top = `${item.box.top * 100}%`;
    box.style.width = `${item.box.width * 100}%`; box.style.height = `${item.box.height * 100}%`;
    if (check) {
      const color = checkColor(item.type);
      box.style.setProperty("--check-box-color", color);
      box.style.setProperty("--check-box-fill", `${color}14`);
      box.style.setProperty("--check-box-fill-highlight", `${color}2B`);
    }
    box.innerHTML = `<span class="comparison-residue-number">${number}</span>${readOnly ? "" : `<button class="btn comparison-residue-delete" type="button" data-remove="${item.id}" aria-label="Remover área ${number}">${iconMarkup("close")}</button>`}`;
    overlay.append(box);
    const row = document.createElement("div");
    row.className = "comparison-residue-row"; row.dataset.occurrenceId = item.id;
    if (check) {
      row.classList.add(`is-${CHECK_STYLES[item.type] || "pending"}`);
      row.style.setProperty("--check-card-accent", checkColor(item.type));
    }
    if (readOnly) {
      const numberLabel = document.createElement("span");
      numberLabel.className = "comparison-residue-number";
      numberLabel.textContent = String(number);
      const identity = document.createElement("span");
      identity.textContent = item.id;
      row.append(numberLabel, identity);
      rows.push(row);
      return;
    }
    row.innerHTML = `<span class="comparison-residue-number">${number}</span><span class="comparison-residue-origin" data-origin></span><select aria-label="Tipo da área ${number}" data-type="${item.id}">${options}</select><small class="comparison-residue-source-classification" data-source-classification></small><button class="btn comparison-residue-delete" type="button" data-remove="${item.id}" aria-label="Remover área ${number}">${iconMarkup("close")}</button>`;
    if (check) {
      const badge = row.querySelector(".comparison-residue-number");
      const origins = [...new Set(item.origins || [item.origin || "MANUAL"])];
      const originText = origins.map(originLabel).join(" + ");
      badge.tabIndex = 0;
      badge.dataset.originTooltip = originText;
      badge.setAttribute("aria-label", `Área ${number}. Origem: ${originText}`);
    }
    const origins = [...new Set(item.origins || [item.origin || "MANUAL"])];
    row.querySelector("[data-origin]").textContent = origins.map(originLabel).join(" + ");
    const sourceClasses = (item.source_classifications || [])
      .filter((source) => typeof source.value === "string")
      .map((source) => `${originLabel(source.origin)}: ${source.value}`);
    if (typeof item.source_classification === "string") {
      sourceClasses.push(`${originLabel(item.origin || "MANUAL")}: ${item.source_classification}`);
    }
    const sourceLabel = [...new Set(sourceClasses)].join(" · ");
    const sourceElement = row.querySelector("[data-source-classification]");
    sourceElement.textContent = sourceLabel || (item.candidate === true ? "Candidato identificado" : "");
    sourceElement.hidden = !sourceElement.textContent;
    if (check && item.type && !row.querySelector(`select option[value="${item.type}"]`)) {
      const legacy = document.createElement("option");
      legacy.value = item.type; legacy.textContent = `Tipo anterior: ${item.type}`;
      row.querySelector("select").append(legacy);
    }
    if (!item.type) {
      const pending = document.createElement("option");
      pending.value = "";
      pending.textContent = "Classificação não mapeada";
      row.querySelector("select").append(pending);
    }
    row.querySelector("select").value = item.type;
    if (check) {
      const button = document.createElement("button");
      button.type = "button"; button.className = "btn comparison-check-sensitize";
      button.dataset.sensitize = item.id; button.textContent = "Sensibilizar";
      button.disabled = !canSensitize;
      button.title = canSensitize ? "Prévia desta área" : "Salve o Check antes de sensibilizar";
      row.append(button);
    }

    if (!check && item.type === "outro") appendNote(row, item, number);
    rows.push(row);
  });
  layers.replaceChildren(...rows);
}

function originLabel(origin) {
  return ({ MAPEAR: "Mapear", SOMMELIER: "Sommelier", MANUAL: "Manual", TRANSPARENT_RECOGNITION: "Reconhecer Transparentes" })[origin] || "Manual";
}

function appendNote(row, item, number) {
  const input = document.createElement("input"); input.type = "text";
  input.placeholder = "Descreva o defeito...";
  input.setAttribute("aria-label", `Descrição da área ${number}`);
  input.dataset.note = item.id; input.value = item.note || "";
  row.append(input);
}
