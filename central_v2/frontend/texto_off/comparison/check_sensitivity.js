import { createMappedSensitivity } from "/texto_off/comparison/mapped_sensitivity.js";

export function createCheckSensitivity(panel, context, draft, page) {
  const mapped = createMappedSensitivity({ provider: context.provider,
    manga: context.manga, chapter: String(context.chapter) });
  panel.querySelector(".comparison-residue-layers").prepend(mapped.element);
  function onClick(event) {
    const button = event.target.closest("[data-sensitize]");
    if (!button || draft().dirty) return;
    const item = draft().occurrences.find((row) => row.id === button.dataset.sensitize);
    if (item) {
      mapped.setSelection({ origin: "check", source: page(), candidate: item.id });
      mapped.element.scrollIntoView?.({ block: "nearest" });
    }
  }
  panel.addEventListener("click", onClick);
  return {
    clear: () => mapped.setSelection(null),
    render() { if (draft().dirty) mapped.setSelection(null); },
    dispose() { panel.removeEventListener("click", onClick); mapped.dispose(); },
  };
}
