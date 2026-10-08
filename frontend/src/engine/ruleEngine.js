/* ============================================================================
   ruleEngine.js  —  the local compliance rule engine
   ============================================================================
   Runs entirely in the browser. It reads the profile from IndexedDB, the
   public rulebook and the public policies feed, and writes checklist items
   back to IndexedDB.

   It makes ZERO network calls. Everything it needs from the server is
   fetched by the caller and handed in as plain data, so this module is
   structurally incapable of leaking the profile.

   Two things generate a checklist item:

     1. Statutory baseline. A rule whose conditions match the profile
        produces a recurring obligation from the compliance calendar even
        when no new circular has been published. These carry
        policy_id = STATUTORY_BASELINE. Without this a new user with no
        matching circulars would see an empty dashboard, which is both a
        bad demo and, more importantly, wrong: GSTR-3B is due whether or
        not CBIC published anything this week.

     2. Circular-triggered. A scraped government circular whose text matches
        a rule's keywords produces an item bound to that policy, carrying
        the circular as its source.

   Threshold handling deserves a note. The profile stores turnover and
   headcount as brackets, never exact figures, so a bracket can straddle a
   statutory threshold. The engine resolves this in favour of surfacing the
   obligation and flags it `threshold_uncertain`, letting the UI say "applies
   if your turnover exceeds Rs 5 crore" rather than silently dropping a
   filing the user may owe. For a compliance tool a false positive costs a
   glance; a false negative costs a penalty.
   ========================================================================= */

import { resolveDueDate, daysUntil } from './dueDates.js';
import {
  getProfile,
  upsertChecklistItems,
  markStaleItems,
} from '../database/localDb.js';

/** Sentinel policy_id for calendar obligations with no triggering circular. */
export const STATUTORY_BASELINE = 0;

/* ------------------------------------------------------- bracket resolution */

function bracketBounds(scale, value) {
  if (!scale || !value) return null;
  if (scale[value]) return scale[value];
  // Tolerate the UI appending words like "employees" to the bracket label.
  const key = Object.keys(scale).find(
    (k) => value.startsWith(k) || value.includes(k),
  );
  return key ? scale[key] : null;
}

/**
 * Compares a bracket against a lower-bound threshold.
 * Returns { applies, uncertain }.
 */
function meetsMinimum(bounds, threshold) {
  if (!bounds) return { applies: true, uncertain: true };
  const [lo, hi] = bounds;
  if (lo >= threshold) return { applies: true, uncertain: false };
  if (hi === null || hi === undefined) return { applies: true, uncertain: true };
  if (hi < threshold) return { applies: false, uncertain: false };
  return { applies: true, uncertain: true }; // bracket straddles the threshold
}

/** Compares a bracket against an upper-bound threshold. */
function underMaximum(bounds, threshold) {
  if (!bounds) return { applies: true, uncertain: true };
  const [lo, hi] = bounds;
  if (hi !== null && hi !== undefined && hi <= threshold) {
    return { applies: true, uncertain: false };
  }
  if (lo >= threshold) return { applies: false, uncertain: false };
  return { applies: true, uncertain: true };
}

/* ------------------------------------------------------ condition evaluation */

/**
 * Evaluates a rule's applicability against the profile.
 * @returns {{applies: boolean, uncertain: boolean, reasons: string[]}}
 */
export function evaluateConditions(rule, profile, scales = {}) {
  const reasons = [];
  let uncertain = false;

  // -- entity type -----------------------------------------------------------
  const appliesTo = rule.applies_to ?? ['all'];
  if (!appliesTo.includes('all')) {
    if (!appliesTo.includes(profile.companyType)) {
      return { applies: false, uncertain: false, reasons: ['entity type'] };
    }
    reasons.push(`applies to ${profile.companyType}`);
  }

  const c = rule.conditions ?? {};

  // -- registration flags ----------------------------------------------------
  if (c.has_gst === true && !profile.hasGST) {
    return { applies: false, uncertain: false, reasons: ['not GST registered'] };
  }
  if (c.has_fssai === true && !profile.hasFSSAI) {
    return { applies: false, uncertain: false, reasons: ['no FSSAI licence'] };
  }
  if (c.has_import_export === true && !profile.hasImportExport) {
    return { applies: false, uncertain: false, reasons: ['no import/export'] };
  }

  // -- industry --------------------------------------------------------------
  if (Array.isArray(c.industry_in) && c.industry_in.length) {
    if (!c.industry_in.includes(profile.industry)) {
      return { applies: false, uncertain: false, reasons: ['industry sector'] };
    }
    reasons.push(`sector is ${profile.industry}`);
  }

  // -- state -----------------------------------------------------------------
  if (Array.isArray(c.states) && c.states.length) {
    if (!c.states.includes(profile.state)) {
      return { applies: false, uncertain: false, reasons: ['state'] };
    }
  }

  // -- headcount -------------------------------------------------------------
  if (c.min_employees != null) {
    const bounds = bracketBounds(scales.employee_ranges, profile.employeeRange);
    const r = meetsMinimum(bounds, c.min_employees);
    if (!r.applies) {
      return { applies: false, uncertain: false, reasons: ['headcount below threshold'] };
    }
    uncertain = uncertain || r.uncertain;
    reasons.push(`${c.min_employees}+ employees`);
  }

  // -- turnover --------------------------------------------------------------
  if (c.turnover_min_inr != null) {
    const bounds = bracketBounds(scales.turnover_ranges, profile.turnoverRange);
    const r = meetsMinimum(bounds, c.turnover_min_inr);
    if (!r.applies) {
      return { applies: false, uncertain: false, reasons: ['turnover below threshold'] };
    }
    uncertain = uncertain || r.uncertain;
    reasons.push(`turnover above ${formatInr(c.turnover_min_inr)}`);
  }
  if (c.turnover_max_inr != null) {
    const bounds = bracketBounds(scales.turnover_ranges, profile.turnoverRange);
    const r = underMaximum(bounds, c.turnover_max_inr);
    if (!r.applies) {
      return { applies: false, uncertain: false, reasons: ['turnover above ceiling'] };
    }
    uncertain = uncertain || r.uncertain;
    reasons.push(`turnover up to ${formatInr(c.turnover_max_inr)}`);
  }

  // -- company age -----------------------------------------------------------
  if (c.max_years_since_incorporation != null) {
    const year = Number(profile.yearOfIncorporation);
    if (year) {
      const age = new Date().getUTCFullYear() - year;
      if (age > c.max_years_since_incorporation) {
        return { applies: false, uncertain: false, reasons: ['company too old'] };
      }
      reasons.push('newly incorporated');
    }
  }

  return { applies: true, uncertain, reasons };
}

function formatInr(n) {
  if (n >= 10000000) return `Rs ${n / 10000000} crore`;
  if (n >= 100000) return `Rs ${n / 100000} lakh`;
  return `Rs ${n}`;
}

/* --------------------------------------------------------- keyword matching */

/**
 * Does this circular concern this rule? Matches on the policy title, summary
 * and category, with word-boundary matching so that "IRN" does not fire on
 * "internal".
 *
 * A single common word is not enough on its own. An RBI circular on
 * "internal audit for regional rural banks" hits the word "audit", which
 * appears in the FSSAI hygiene rule, and would otherwise land a food-safety
 * action on a bank circular. So a match needs corroboration: either the
 * issuing portal agrees with the rule's regulator, or a distinctive keyword
 * fired (a multi-word phrase or an acronym), or two or more keywords fired
 * independently. Weak single-word hits alone are rejected.
 */
export function matchesPolicy(rule, policy) {
  const haystack = [policy.title, policy.summary, policy.category]
    .filter(Boolean)
    .join(' ')
    .toLowerCase();

  const matched = (rule.keywords ?? []).filter((kw) => {
    const needle = kw.toLowerCase();
    // Multi-word phrases: plain substring is correct and cheap.
    if (needle.includes(' ')) return haystack.includes(needle);
    const escaped = needle.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    return new RegExp(`\\b${escaped}\\b`, 'i').test(haystack);
  });

  // The issuing body agreeing with the rule's source is corroboration, not
  // a match on its own: CBIC publishes plenty that has nothing to do with
  // e-invoicing.
  const portalMatch = Boolean(
    policy.portal &&
      rule.source_body &&
      policy.portal.toUpperCase().includes(rule.source_body.toUpperCase()),
  );

  // A keyword is distinctive if it is a phrase, a form number, or an
  // acronym written in caps in the rulebook (FSSAI, HSN, IRN, GSTR-3B).
  const isDistinctive = (kw) =>
    kw.includes(' ') || kw.includes('-') || /[A-Z]{2,}/.test(kw);
  const distinctive = matched.filter(isDistinctive);

  /*
     Cross-regulator veto. Each regulator writes about food, so vocabulary
     overlaps heavily across their circulars: an FSSAI consultation paper on
     beverage standards contains the phrase "Food Products Standards", which
     matched the CBIC rule about GST rates on food products and put a tax
     action on a food-standards document. An end-to-end run surfaced it.

     A rule is bound to the regulator that issues the obligation, so when the
     circular's portal is a regulator we track and it is not that regulator,
     the match is wrong regardless of how many keywords hit. An unrecognised
     portal (a PIB release, an aggregator feed) carries no such signal, so
     matching there still falls back to keyword corroboration.
  */
  const KNOWN_REGULATORS = ['MCA', 'CBIC', 'GST', 'FSSAI'];
  const policyPortal = (policy.portal ?? '').toUpperCase();
  const isKnownPortal = KNOWN_REGULATORS.some((r) => policyPortal.includes(r));
  // CBIC and the GST portal are the same regulator for our purposes.
  const sameRegulator =
    portalMatch ||
    (rule.source_body === 'CBIC' && policyPortal.includes('GST')) ||
    (rule.source_body === 'GST' && policyPortal.includes('CBIC'));

  if (isKnownPortal && !sameRegulator) {
    return {
      matched: false,
      matchedKeywords: matched,
      distinctiveKeywords: distinctive,
      portalMatch: false,
      rejectedBy: 'different regulator',
      confidence: 0,
    };
  }

  const corroborated =
    portalMatch || distinctive.length > 0 || matched.length >= 2;

  return {
    matched: matched.length > 0 && corroborated,
    matchedKeywords: matched,
    distinctiveKeywords: distinctive,
    portalMatch,
    confidence:
      Math.min(1, (matched.length + distinctive.length) / 4) *
      (portalMatch ? 1 : 0.75),
  };
}

/* ------------------------------------------------------------ urgency logic */

const URGENCY_ORDER = ['low', 'medium', 'high', 'critical'];

function escalate(base, policyUrgency, days) {
  let idx = Math.max(0, URGENCY_ORDER.indexOf(base || 'low'));

  // A circular the pipeline flagged as urgent lifts the rule's baseline.
  const pIdx = URGENCY_ORDER.indexOf((policyUrgency || '').toLowerCase());
  if (pIdx > idx) idx = pIdx;

  // Proximity to the deadline dominates everything else.
  if (days != null) {
    if (days < 0) idx = URGENCY_ORDER.indexOf('critical');
    else if (days <= 3) idx = Math.max(idx, URGENCY_ORDER.indexOf('critical'));
    else if (days <= 7) idx = Math.max(idx, URGENCY_ORDER.indexOf('high'));
  }
  return URGENCY_ORDER[idx];
}

/* ------------------------------------------------------------- item building */

function buildItem({ rule, policy, conditionResult, match, today }) {
  const { date, basis } = resolveDueDate(rule.due, {
    profile: conditionResult.profile,
    policy,
    today,
  });
  const days = daysUntil(date, today);

  return {
    rule_id: rule.id,
    policy_id: policy ? policy.id : STATUTORY_BASELINE,
    title: rule.title,
    category: rule.category,
    form: rule.form ?? null,
    source_body: rule.source_body,
    citation: rule.citation,
    action: rule.action,
    penalty: rule.penalty,
    recurrence: rule.recurrence,
    due_date: date,
    due_basis: basis,
    days_until: days,
    // A one-time filing that was never made stays open rather than expiring,
    // so the checklist can legitimately carry a past due date.
    overdue: days != null && days < 0,
    urgency: escalate(rule.urgency, policy?.urgency, days),
    origin: policy ? 'circular' : 'statutory_calendar',
    threshold_uncertain: conditionResult.uncertain,
    why_applies: conditionResult.reasons,
    matched_keywords: match?.matchedKeywords ?? [],
    match_confidence: match?.confidence ?? null,
    source_title: policy?.title ?? 'Statutory compliance calendar',
    source_url: policy?.source_url ?? null,
    obligation: policy?.obligation ?? null,
    source_date: policy?.published_at ?? policy?.scraped_at ?? null,
    ai_summary: null,
  };
}

/* ------------------------------------------------------------------ the run */

/**
 * The main entry point.
 *
 * @param {object}   profile   local profile (never sent anywhere)
 * @param {object[]} policies  public policies feed
 * @param {object}   rulebook  { rules, bracket_scales }
 * @param {Date}     today     injectable for tests
 */
export function generateChecklist(profile, policies, rulebook, today = new Date()) {
  const rules = rulebook.rules ?? [];
  const scales = rulebook.bracket_scales ?? {};
  const items = [];

  for (const rule of rules) {
    const cond = evaluateConditions(rule, profile, scales);
    if (!cond.applies) continue;
    cond.profile = profile;

    // Circular-triggered items first, so we know whether a baseline item
    // would be redundant.
    const triggered = [];
    for (const policy of policies) {
      const match = matchesPolicy(rule, policy);
      if (!match.matched) continue;
      triggered.push(
        buildItem({ rule, policy, conditionResult: cond, match, today }),
      );
    }
    items.push(...triggered);

    // A rule dated relative to a circular cannot exist without one.
    const needsCircular = rule.due?.type === 'days_from_policy';

    // Emit the statutory-calendar item only when no circular already
    // surfaced this obligation. Otherwise the user sees the same action
    // twice, once with a citable source and once without.
    if (!needsCircular && triggered.length === 0) {
      items.push(buildItem({ rule, policy: null, conditionResult: cond, today }));
    }
  }

  return items;
}

/**
 * Reads the profile from IndexedDB, generates the checklist, and persists it.
 * Called after onboarding, after a profile edit, and after a policies sync.
 */
export async function runRuleEngine({ policies, rulebook, today = new Date() }) {
  const profile = await getProfile();
  if (!profile) {
    return { ran: false, reason: 'no local profile' };
  }

  const items = generateChecklist(profile, policies, rulebook, today);
  const { added, refreshed } = await upsertChecklistItems(items);
  const retired = await markStaleItems(
    items.map((i) => [i.rule_id, i.policy_id]),
  );

  return {
    ran: true,
    generated: items.length,
    added,
    refreshed,
    retired,
    rulesEvaluated: (rulebook.rules ?? []).length,
    policiesEvaluated: policies.length,
  };
}

export default runRuleEngine;
