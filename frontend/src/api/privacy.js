/* ============================================================================
   privacy.js  —  the outbound privacy boundary
   ============================================================================
   Normify's central claim is that identifying business data never reaches the
   server. A claim like that is worth only as much as its enforcement, so it
   is enforced here, in one place, by code that runs before every outbound
   request rather than by a convention that reviewers have to trust.

   Two independent mechanisms, deliberately overlapping:

     1. Construction. `projectProfile` builds the outbound object by copying
        an explicit allowlist of fields. Anything added to the profile later
        is excluded by default. This is the mechanism that prevents leaks.

     2. Verification. `assertNoIdentifiers` re-reads the finished payload and
        throws if it can find any of the profile's own identifying values, or
        an identifier-shaped string in the part Normify generated. This is
        the mechanism that catches mistakes in the first one.

   The second check exists because the first one is only as good as the
   allowlist. If someone widens the allowlist, or interpolates a field
   directly into a prompt string, verification fails loudly at the point of
   the call rather than silently succeeding in production.
   ========================================================================= */

/**
 * The complete set of profile fields permitted to leave the device, matching
 * section 3.5 of the technical study. Everything is a bracket or a category;
 * nothing identifies a specific company.
 *
 * Turnover is deliberately absent. The rule engine needs it locally to apply
 * statutory thresholds, but the LLM does not need it to write a relevant
 * summary, and a turnover bracket combined with state and sector narrows a
 * company far more than any of those fields alone.
 */
export const ALLOWED_PROFILE_FIELDS = Object.freeze([
  'companyType',
  'employeeRange',
  'state',
  'industry',
  'hasGST',
  'hasFSSAI',
  'hasImportExport',
]);

/**
 * Profile fields that must never be sent. Excluded from the projection and
 * shown to the user as withheld.
 */
export const FORBIDDEN_PROFILE_FIELDS = Object.freeze([
  'companyName',
  'fullName',
  'cin',
  'gstin',
  'pan',
  'email',
  'fssaiLicenceNumber',
  'turnoverRange',
  'yearOfIncorporation',
  'directorNames',
]);

/**
 * The subset whose *values* are searched for in the outgoing payload.
 *
 * Not every forbidden field can be scanned for by value. `yearOfIncorporation`
 * is the clear case: it is a bare four-digit year, and a prompt legitimately
 * contains dates, citations and statute years, so scanning for "2024" blocks
 * valid requests rather than leaks. An end-to-end run caught exactly that, on
 * a checklist item whose due date happened to fall in the profile's
 * incorporation year.
 *
 * The field stays excluded from the projection, so it is still never sent
 * deliberately. It is only the value-collision check that skips it.
 */
export const SCANNED_PROFILE_FIELDS = Object.freeze([
  'companyName',
  'fullName',
  'cin',
  'gstin',
  'pan',
  'email',
  'fssaiLicenceNumber',
  'turnoverRange',
  'directorNames',
]);

/** Identifier shapes, used only on Normify-generated text. */
const IDENTIFIER_PATTERNS = Object.freeze([
  { name: 'GSTIN', re: /\b\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]\b/ },
  { name: 'CIN', re: /\b[LUu]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6}\b/i },
  { name: 'PAN', re: /\b[A-Z]{5}\d{4}[A-Z]\b/ },
  { name: 'email address', re: /\b[\w.+-]+@[\w-]+\.[\w.]{2,}\b/ },
  { name: 'Aadhaar-like number', re: /\b\d{4}\s?\d{4}\s?\d{4}\b/ },
]);

export class PrivacyViolationError extends Error {
  constructor(message, detail) {
    super(message);
    this.name = 'PrivacyViolationError';
    this.detail = detail;
  }
}

/**
 * Copies only the allowlisted fields out of the local profile. This is the
 * only function permitted to read the profile for outbound purposes.
 */
export function projectProfile(profile) {
  const out = {};
  for (const field of ALLOWED_PROFILE_FIELDS) {
    if (profile?.[field] !== undefined && profile[field] !== null && profile[field] !== '') {
      out[field] = profile[field];
    }
  }
  return out;
}

/** Values from the profile that must not appear anywhere in the payload. */
function forbiddenValues(profile) {
  const values = [];
  for (const field of SCANNED_PROFILE_FIELDS) {
    const v = profile?.[field];
    if (v == null) continue;
    if (Array.isArray(v)) {
      values.push(...v.map(String));
    } else {
      values.push(String(v));
    }
  }
  return (
    values
      .map((v) => v.trim())
      // Short values would collide with ordinary words and make the guard
      // fire on everything, which is as useless as not having one.
      .filter((v) => v.length >= 4)
      // A purely numeric value shorter than a licence number is a year, a
      // pincode or a quantity, all of which appear legitimately in circular
      // text and none of which identify a company on their own.
      .filter((v) => !(/^\d+$/.test(v) && v.length < 8))
  );
}

/**
 * Verifies a finished payload before it is sent.
 *
 * @param {string} payload     the full serialised request body
 * @param {object} profile     the local profile, used to know what to look for
 * @param {string} generated   the Normify-authored portion only, excluding
 *                             public circular text (government documents may
 *                             legitimately quote an example GSTIN, and that
 *                             is not a leak of this user's data)
 * @throws {PrivacyViolationError}
 */
export function assertNoIdentifiers(payload, profile, generated = '') {
  const haystack = String(payload);
  const lower = haystack.toLowerCase();

  for (const value of forbiddenValues(profile)) {
    if (lower.includes(value.toLowerCase())) {
      throw new PrivacyViolationError(
        'Blocked an outbound request that contained identifying company data.',
        { kind: 'profile_value_leak', value },
      );
    }
  }

  for (const { name, re } of IDENTIFIER_PATTERNS) {
    if (re.test(generated)) {
      throw new PrivacyViolationError(
        `Blocked an outbound request containing something shaped like a ${name}.`,
        { kind: 'identifier_pattern', pattern: name },
      );
    }
  }

  return true;
}

/**
 * Returns a plain-language account of exactly what a request will send, for
 * display in the UI before the user triggers it. The privacy guarantee is
 * only useful if the user can see it, so the app shows this rather than
 * asking them to read the report.
 */
export function describeOutboundPayload(profile) {
  const projected = projectProfile(profile);
  return {
    sent: Object.entries(projected).map(([k, v]) => ({
      field: k,
      value: typeof v === 'boolean' ? (v ? 'yes' : 'no') : v,
    })),
    withheld: FORBIDDEN_PROFILE_FIELDS.filter(
      (f) => profile?.[f] != null && profile[f] !== '',
    ),
  };
}
