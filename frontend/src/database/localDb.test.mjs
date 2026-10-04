/* ============================================================================
   localDb.test.mjs — checks for profile identity and checklist ownership
   ============================================================================
   Dexie needs a real IndexedDB, which Node does not have, so this tests the
   decision function rather than the database call. That function is the whole
   of the bug: whether two profiles are the same company decides whether the
   previous company's completed items are inherited.

   The bug it guards against was found in the running app. A profile was
   replaced with a different company and the new company's dashboard showed
   six obligations already completed, including an annual return it had never
   filed. Checklist rows are keyed by rule and circular with no reference to
   a company, and the engine preserves status on re-run so that editing your
   own profile does not wipe your ticks. Correct for an edit, wrong for a
   replacement.

       node --test src/database/localDb.test.mjs
   ========================================================================= */

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { profileIdentity } from './localDb.js';

test('the same company is recognised across edits', () => {
  const before = {
    companyName: 'Agrawal Industries',
    cin: 'U15490MH2024PTC123456',
    hasFSSAI: true,
  };
  // Same company, FSSAI toggled off and the name retyped with different
  // spacing. Ticked-off items must survive this.
  const after = {
    companyName: '  agrawal industries ',
    cin: 'U15490MH2024PTC123456',
    hasFSSAI: false,
  };
  assert.equal(profileIdentity(before), profileIdentity(after));
});

test('a different company is recognised as different', () => {
  const agrawal = { companyName: 'Agrawal Industries', cin: 'U15490MH2024PTC123456' };
  const abc = { companyName: 'ABC Industries', cin: 'U15490MH2025PTC999999' };
  assert.notEqual(profileIdentity(agrawal), profileIdentity(abc));
});

test('identity prefers CIN over the company name', () => {
  // A company that renames itself is still the same company and keeps its
  // checklist.
  const before = { companyName: 'Old Name Pvt Ltd', cin: 'U15490MH2024PTC123456' };
  const after = { companyName: 'New Name Pvt Ltd', cin: 'U15490MH2024PTC123456' };
  assert.equal(profileIdentity(before), profileIdentity(after));
});

test('GSTIN is used when there is no CIN', () => {
  const before = { companyName: 'A Firm', gstin: '27AAAPA1234A1Z5' };
  const after = { companyName: 'A Firm Renamed', gstin: '27AAAPA1234A1Z5' };
  assert.equal(profileIdentity(before), profileIdentity(after));
});

test('the name is the fallback for a business with no registrations', () => {
  const sole = { companyName: 'Corner Store' };
  assert.equal(profileIdentity(sole), 'corner store');
});

test('casing and whitespace do not make a new company', () => {
  assert.equal(
    profileIdentity({ companyName: '  Corner Store  ' }),
    profileIdentity({ companyName: 'corner store' }),
  );
});

test('an empty or missing profile has no identity', () => {
  assert.equal(profileIdentity(null), null);
  assert.equal(profileIdentity(undefined), null);
  assert.equal(profileIdentity({}), null);
  assert.equal(profileIdentity({ companyName: '   ' }), null);
});

test('a first profile is not treated as a company change', () => {
  // saveProfile only clears the checklist when there IS a previous profile
  // AND its identity differs. Onboarding must not be a "change".
  const previous = null;
  const next = { companyName: 'Agrawal Industries' };
  const changed =
    previous && profileIdentity(previous) !== profileIdentity(next);
  assert.ok(!changed, 'onboarding should not count as replacing a company');
});
