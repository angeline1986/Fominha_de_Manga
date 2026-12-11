const CONTEXT_PARAMS = ["provider", "manga", "chapter", "step", "comparisonMode", "scope", "layout"];

function comparisonParams(context, extra = {}) {
  const params = new URLSearchParams();
  for (const key of CONTEXT_PARAMS) {
    const value = context[key];
    if (value != null) params.set(key, String(value));
  }
  for (const [key, value] of Object.entries(extra)) {
    if (value != null) params.set(key, String(value));
  }
  return params;
}

export async function fetchComparison(context, signal) {
  const query = comparisonParams(context);
  const response = await fetch(`/api/textoff/comparison?${query}`, { signal, cache: "no-store" });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Não foi possível carregar a comparação.");
  return data;
}

export function comparisonImageUrl(context, page, side) {
  if (side === "final" && !page.final_available) return null;
  const query = comparisonParams(context, { page: page.id, version: page.version, side });
  return `/api/textoff/comparison/image?${query}`;
}

export function sensitivityImageUrl(context, page, percent) {
  const query = comparisonParams(context, {
    page: page.id, version: page.version, side: "sensitized", sensitivity: percent,
  });
  return `/api/textoff/comparison/image?${query}`;
}

async function sensitivityPost(action, payload) {
  const response = await fetch(`/api/textoff/sensitivity/final/${action}`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload), cache: "no-store",
  });
  const data = await response.json();
  if (!response.ok) {
    const error = new Error(data.error || "Falha ao consultar o Consolidado Final.");
    error.status = response.status;
    throw error;
  }
  return data;
}

export const getSensitivityProposal = (payload) => sensitivityPost("proposal", payload);
export const applySensitivity = (payload) => sensitivityPost("apply", payload);

async function mappedPost(action, payload) {
  const response = await fetch(`/api/textoff/sensitivity/mapped/${action}`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload), cache: "no-store",
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Falha ao sensibilizar o balão.");
  return data;
}

export const getMappedSensitivityProposal = (payload) => mappedPost("proposal", payload);
export const applyMappedSensitivity = (payload) => mappedPost("apply", payload);
