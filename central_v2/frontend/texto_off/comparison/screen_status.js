export function drawComparisonState(state, pageState) {
  state.hidden = pageState === "ready";
  if (pageState === "loading" && !state.textContent) state.textContent = "Carregando imagens da comparação…";
  if (pageState === "empty") state.textContent = "Nenhum resultado atual disponível para comparação.";
  if (pageState === "error" && !state.textContent) state.textContent = "Não foi possível carregar a comparação.";
}
