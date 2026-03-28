/**
 * ruleEngine.js — Local rule matching running entirely in the browser.
 * Loads rules from the public rules.json bundle and classifies a text snippet.
 */

let _rules = null;

async function loadRules() {
    if (_rules) return _rules;
    const res = await fetch("/engine/rules.json");
    _rules = await res.json();
    return _rules;
}

/**
 * Classify text client-side against the keyword rulebook.
 * @param {string} text
 * @returns {Promise<{categoryId: string, categoryLabel: string, confidence: number, keywords: string[]}>}
 */
export async function classifyLocal(text) {
    const rules = await loadRules();
    const lower = text.toLowerCase();
    let best = null;
    let bestScore = 0;

    for (const cat of rules.categories) {
        const hits = cat.keywords.filter((kw) => lower.includes(kw.toLowerCase()));
        const score = hits.length / cat.keywords.length;
        if (score > bestScore) {
            bestScore = score;
            best = { categoryId: cat.id, categoryLabel: cat.label, confidence: score, keywords: hits };
        }
    }

    return best ?? { categoryId: "unknown", categoryLabel: "Unclassified", confidence: 0, keywords: [] };
}

/**
 * Score urgency client-side.
 * @param {string} text
 * @returns {Promise<{level: string, score: number}>}
 */
export async function scoreUrgencyLocal(text) {
    const rules = await loadRules();
    const lower = text.toLowerCase();
    const order = ["critical", "high", "medium", "low"];
    const scores = { critical: 1.0, high: 0.75, medium: 0.5, low: 0.25 };

    for (const level of order) {
        const phrases = rules.urgency_signals[level] || [];
        if (phrases.some((p) => lower.includes(p.toLowerCase()))) {
            return { level, score: scores[level] };
        }
    }
    return { level: "low", score: 0.25 };
}
