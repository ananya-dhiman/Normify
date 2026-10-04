/* ============================================================================
   client.js  —  server access for public data only
   ============================================================================
   Every function here fetches public government data or posts an already
   anonymised payload. None of them accept the local profile as an argument,
   which is the simplest way to guarantee they cannot send it.
   ========================================================================= */

const BASE_URL = import.meta.env?.VITE_API_URL ?? 'http://localhost:8000';

async function getJson(path, { signal } = {}) {
  const res = await fetch(`${BASE_URL}${path}`, {
    method: 'GET',
    headers: { Accept: 'application/json' },
    signal,
  });
  if (!res.ok) {
    throw new Error(`GET ${path} failed with ${res.status}`);
  }
  return res.json();
}

/** GET /policies — the public feed of processed circulars. */
export async function fetchPolicies({ category, urgency, limit = 100, offset = 0 } = {}) {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (category) params.set('category', category);
  if (urgency) params.set('urgency', urgency);
  const data = await getJson(`/policies?${params}`);
  return data.items ?? [];
}

/** GET /policies/{id} — full text of one circular. */
export async function fetchPolicy(id) {
  return getJson(`/policies/${id}`);
}

/** GET /rules — the public rulebook. Cached aggressively; it changes rarely. */
export async function fetchRulebook() {
  return getJson('/rules');
}

/** GET /categories — the compliance category list. */
export async function fetchCategories() {
  return getJson('/categories');
}

/** GET /health — used to show an honest offline state in the UI. */
export async function checkHealth() {
  try {
    const data = await getJson('/health');
    return { online: true, ...data };
  } catch {
    return { online: false };
  }
}

/**
 * POST /summarise — the only outbound write.
 *
 * Takes a finished prompt string, never a profile. The prompt is built and
 * verified in llmService.js before it reaches this function, so that the
 * privacy boundary sits in one auditable place rather than being spread
 * across the network layer.
 */
export async function postSummarise(prompt) {
  const res = await fetch(`${BASE_URL}/summarise`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ prompt }),
  });
  if (!res.ok) {
    throw new Error(`POST /summarise failed with ${res.status}`);
  }
  return res.json();
}

export { BASE_URL };
