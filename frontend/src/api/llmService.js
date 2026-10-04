/* ============================================================================
   llmService.js  —  context-specific summaries without identity disclosure
   ============================================================================
   Implements Option C from section 3.5 of the technical study. The rule engine
   has already decided, locally, that a given circular applies to this user.
   The model therefore does not need to know which company is asking; it needs
   only enough category context to write a relevant action summary.

   There is no free-text input anywhere in this path. The prompt is assembled
   programmatically from an allowlisted projection of the local profile, so
   there is no field in which a user could type their company name and have it
   sent onward without noticing.
   ========================================================================= */

import { postSummarise } from './client.js';
import {
  projectProfile,
  assertNoIdentifiers,
  describeOutboundPayload,
  PrivacyViolationError,
} from './privacy.js';
import { saveItemSummary, getProfile } from '../database/localDb.js';

/** Renders the allowlisted projection as prompt context. */
function renderContext(projected) {
  const lines = [];
  if (projected.companyType) lines.push(`Entity type: ${projected.companyType}`);
  if (projected.industry) lines.push(`Sector: ${projected.industry}`);
  if (projected.state) lines.push(`State of registration: ${projected.state}`);
  if (projected.employeeRange) lines.push(`Headcount band: ${projected.employeeRange}`);
  if (projected.hasGST !== undefined) {
    lines.push(`GST registered: ${projected.hasGST ? 'yes' : 'no'}`);
  }
  if (projected.hasFSSAI !== undefined) {
    lines.push(`Holds an FSSAI licence: ${projected.hasFSSAI ? 'yes' : 'no'}`);
  }
  if (projected.hasImportExport !== undefined) {
    lines.push(`Imports or exports food: ${projected.hasImportExport ? 'yes' : 'no'}`);
  }
  return lines.join('\n');
}

/**
 * Builds the anonymised prompt.
 *
 * Returns both the prompt and the Normify-authored portion of it, so the
 * guard can pattern-check what we generated without false-positiving on
 * identifier-shaped strings that legitimately appear in a public circular.
 */
export function buildAnonymisedPrompt(profile, item, circularText = '') {
  const projected = projectProfile(profile);
  const context = renderContext(projected);

  const generated = [
    'You are a compliance analyst writing for an Indian business.',
    '',
    'Business context (category information only, no identity):',
    context,
    '',
    `Obligation under review: ${item.title}`,
    `Regulator: ${item.source_body}`,
    `Statutory basis: ${item.citation}`,
    item.form ? `Form: ${item.form}` : '',
    item.due_date ? `Due date: ${item.due_date} (${item.due_basis})` : '',
    '',
    'Write two plain-English sentences telling this category of business what',
    'it must actually do and by when. Name the form. Do not restate the law.',
    'Do not speculate about the business beyond the context given above.',
  ]
    .filter(Boolean)
    .join('\n');

  const prompt = circularText
    ? `${generated}\n\nSource circular text (public government document):\n${circularText}`
    : generated;

  return { prompt, generated, projected };
}

/**
 * Requests a context-specific summary for one checklist item and caches it
 * locally. Throws PrivacyViolationError before any network call if the
 * outbound payload would carry identifying data.
 */
export async function explainChecklistItem(item, { circularText = '', profile } = {}) {
  const localProfile = profile ?? (await getProfile());
  if (!localProfile) throw new Error('No local profile');

  const { prompt, generated } = buildAnonymisedPrompt(localProfile, item, circularText);

  // Verify before sending. This throws rather than sanitising, because
  // silently stripping a leaked field would hide the bug that caused it.
  assertNoIdentifiers(JSON.stringify({ prompt }), localProfile, generated);

  const { summary } = await postSummarise(prompt);
  if (item.id != null) {
    await saveItemSummary(item.id, summary);
  }
  return summary;
}

/**
 * What the app will send, for display in the UI next to the button that
 * sends it. Lets the user verify the privacy claim themselves rather than
 * taking it on trust.
 */
export async function previewOutbound(item, { circularText = '', profile } = {}) {
  const localProfile = profile ?? (await getProfile());
  const { prompt } = buildAnonymisedPrompt(localProfile, item, circularText);
  return { prompt, ...describeOutboundPayload(localProfile) };
}

export { PrivacyViolationError };
