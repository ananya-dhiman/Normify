/**
 * llmService.js — Anonymised prompt builder + /summarise API caller.
 * Strips PII from user-supplied text before sending to the backend.
 */

const API_BASE = import.meta.env.VITE_API_BASE ?? "http://localhost:8000";

/** Remove email addresses, phone numbers, and Aadhaar-like numbers from text. */
function anonymise(text) {
    return text
        .replace(/\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b/gi, "[EMAIL]")
        .replace(/\b\d{10}\b/g, "[PHONE]")
        .replace(/\b\d{4}\s?\d{4}\s?\d{4}\b/g, "[AADHAAR]");
}

/**
 * Request a summary of a policy text via the /summarise endpoint.
 * @param {string} text   Raw policy text (will be anonymised before sending)
 * @param {number} maxTokens
 * @returns {Promise<string>} summary
 */
export async function summarisePolicy(text, maxTokens = 200) {
    const clean = anonymise(text);
    const res = await fetch(`${API_BASE}/summarise/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: clean, max_tokens: maxTokens }),
    });
    if (!res.ok) throw new Error(`Summarise failed: ${res.status}`);
    const data = await res.json();
    return data.summary;
}
