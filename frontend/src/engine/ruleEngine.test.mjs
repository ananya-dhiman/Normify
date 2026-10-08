/* Node smoke test for the pure rule-engine logic.
   Run from frontend/:  node src/engine/ruleEngine.test.mjs            */

import { readFileSync } from 'node:fs';
import assert from 'node:assert';

// Dexie touches indexedDB only on open, but localDb constructs a Dexie
// instance at module load, so give it a stub before importing.
if (typeof globalThis.indexedDB === 'undefined') {
  globalThis.indexedDB = { open: () => ({}) };
}

const { generateChecklist, evaluateConditions, matchesPolicy, STATUTORY_BASELINE } =
  await import('./ruleEngine.js');
const { resolveDueDate, daysUntil } = await import('./dueDates.js');

const rulebook = JSON.parse(
  readFileSync('../backend/engine/rules.json', 'utf8'),
);
const TODAY = new Date('2026-09-10T00:00:00Z');

let pass = 0;
const check = (name, fn) => {
  try {
    fn();
    console.log(`  ok    ${name}`);
    pass += 1;
  } catch (e) {
    console.log(`  FAIL  ${name}\n        ${e.message}`);
    process.exitCode = 1;
  }
};

/* --------------------------------------------------------------- profiles */

const foodPvtLtd = {
  companyName: 'Test Foods Pvt Ltd',
  companyType: 'Private Limited (Pvt Ltd)',
  state: 'Maharashtra',
  yearOfIncorporation: '2024',
  industry: 'Food & Beverage / Restaurant',
  employeeRange: '20–49',
  turnoverRange: '₹5 Cr – ₹20 Cr',
  hasGST: true,
  hasFSSAI: true,
  hasImportExport: false,
};

const tinySoleProp = {
  ...foodPvtLtd,
  companyName: 'Corner Snacks',
  companyType: 'Sole Proprietorship',
  employeeRange: '1–9',
  turnoverRange: 'Below ₹20 Lakhs',
  hasFSSAI: true,
  hasGST: false,
  yearOfIncorporation: '2019',
};

const saasLlp = {
  ...foodPvtLtd,
  companyName: 'Ledger LLP',
  companyType: 'Limited Liability Partnership (LLP)',
  industry: 'SaaS / Technology',
  hasFSSAI: false,
  hasGST: true,
  yearOfIncorporation: '2020',
};

/* --------------------------------------------------------------- policies */

const policies = [
  {
    id: 101,
    title: 'Revised food labelling requirements for pre-packaged foods',
    summary: 'FSSAI notifies changes to nutritional labelling and allergen declaration.',
    portal: 'FSSAI',
    category: 'Food Safety & Standards (FSSAI)',
    urgency: 'high',
    published_at: '2026-09-01',
    source_url: 'https://fssai.gov.in/x',
  },
  {
    id: 102,
    title: 'GST rate change on namkeen and savoury snack HSN 2106',
    summary: 'Rate notification revising classification of branded namkeen.',
    portal: 'CBIC',
    category: 'Tax & GST Compliance',
    urgency: 'critical',
    published_at: '2026-09-05',
    source_url: 'https://cbic.gov.in/y',
  },
  {
    id: 103,
    title: 'Master circular on internal audit for regional rural banks',
    summary: 'Unrelated banking circular.',
    portal: 'RBI',
    category: 'Financial Reporting & Disclosure',
    urgency: 'low',
    published_at: '2026-09-02',
    source_url: 'https://rbi.org.in/z',
  },
];

/* ------------------------------------------------------------------ tests */

console.log('\nrulebook');
check('loads 27 rules across three bodies', () => {
  assert.equal(rulebook.rules.length, 27);
  const bodies = new Set(rulebook.rules.map((r) => r.source_body));
  assert.deepEqual([...bodies].sort(), ['CBIC', 'FSSAI', 'MCA']);
});
check('every rule has citation, penalty, action and due type', () => {
  for (const r of rulebook.rules) {
    assert.ok(r.citation, `${r.id} missing citation`);
    assert.ok(r.penalty, `${r.id} missing penalty`);
    assert.ok(r.action, `${r.id} missing action`);
    assert.ok(r.due?.type, `${r.id} missing due.type`);
  }
});

console.log('\ndue dates');
check('fixed_annual rolls to next year once passed', () => {
  // 31 May 2026 is behind us on 10 Sep 2026.
  const r = resolveDueDate({ type: 'fixed_annual', month: 5, day: 31 }, { today: TODAY });
  assert.equal(r.date, '2027-05-31');
});
check('fixed_annual stays in year when ahead', () => {
  const r = resolveDueDate({ type: 'fixed_annual', month: 12, day: 31 }, { today: TODAY });
  assert.equal(r.date, '2026-12-31');
});
check('monthly_day picks this month when ahead', () => {
  const r = resolveDueDate({ type: 'monthly_day', day: 20 }, { today: TODAY });
  assert.equal(r.date, '2026-09-20');
});
check('monthly_day rolls to next month when passed', () => {
  const r = resolveDueDate({ type: 'monthly_day', day: 5 }, { today: TODAY });
  assert.equal(r.date, '2026-10-05');
});
check('half_yearly picks the nearer of two dates', () => {
  const r = resolveDueDate(
    { type: 'half_yearly', dates: [[4, 30], [10, 31]] },
    { today: TODAY },
  );
  assert.equal(r.date, '2026-10-31');
});
check('days_from_policy anchors on the circular date', () => {
  const r = resolveDueDate(
    { type: 'days_from_policy', days: 90 },
    { today: TODAY, policy: policies[0] },
  );
  assert.equal(r.date, '2026-11-30');
});
check('days_from_policy never returns a past date', () => {
  const r = resolveDueDate(
    { type: 'days_from_policy', days: 15 },
    { today: TODAY, policy: { published_at: '2020-01-01' } },
  );
  assert.ok(r.date > '2026-09-10', `got ${r.date}`);
});
check('licence expiry due date needs the expiry field', () => {
  const a = resolveDueDate(
    { type: 'days_before_licence_expiry', days: 30 },
    { today: TODAY, profile: {} },
  );
  assert.equal(a.date, null);
  const b = resolveDueDate(
    { type: 'days_before_licence_expiry', days: 30 },
    { today: TODAY, profile: { fssaiLicenceExpiry: '2027-01-15' } },
  );
  assert.equal(b.date, '2026-12-16');
});
check('daysUntil is signed and correct', () => {
  assert.equal(daysUntil('2026-09-20', TODAY), 10);
  assert.equal(daysUntil('2026-09-01', TODAY), -9);
  assert.equal(daysUntil(null, TODAY), null);
});

console.log('\nconditions');
const scales = rulebook.bracket_scales;
const byId = Object.fromEntries(rulebook.rules.map((r) => [r.id, r]));

check('LLP is excluded from MGT-7 but gets Form 11', () => {
  assert.equal(evaluateConditions(byId.mca_mgt7, saasLlp, scales).applies, false);
  assert.equal(evaluateConditions(byId.mca_llp_form11, saasLlp, scales).applies, true);
});
check('Pvt Ltd is excluded from LLP Form 8', () => {
  assert.equal(evaluateConditions(byId.mca_llp_form8, foodPvtLtd, scales).applies, false);
});
check('sole proprietorship gets no MCA annual return', () => {
  assert.equal(evaluateConditions(byId.mca_mgt7, tinySoleProp, scales).applies, false);
  assert.equal(evaluateConditions(byId.mca_aoc4, tinySoleProp, scales).applies, false);
});
check('non-GST business is excluded from GSTR-3B', () => {
  assert.equal(evaluateConditions(byId.gst_gstr3b, tinySoleProp, scales).applies, false);
  assert.equal(evaluateConditions(byId.gst_gstr3b, foodPvtLtd, scales).applies, true);
});
check('non-FSSAI business is excluded from food rules', () => {
  assert.equal(evaluateConditions(byId.fssai_labelling, saasLlp, scales).applies, false);
});
check('e-invoicing applies above the 5 crore threshold', () => {
  // Bracket is 5-20 Cr, lower bound equals the threshold, so certain.
  const r = evaluateConditions(byId.gst_einvoice, foodPvtLtd, scales);
  assert.equal(r.applies, true);
  assert.equal(r.uncertain, false);
});
check('e-invoicing does not apply to a sub-20-lakh business', () => {
  const r = evaluateConditions(byId.gst_einvoice, { ...tinySoleProp, hasGST: true }, scales);
  assert.equal(r.applies, false);
});
check('a straddling bracket applies but is flagged uncertain', () => {
  // GSTR-9 needs turnover above 2 Cr; the 1.5-5 Cr bracket straddles it.
  const straddler = { ...foodPvtLtd, turnoverRange: '₹1.5 Cr – ₹5 Cr' };
  const r = evaluateConditions(byId.gst_gstr9, straddler, scales);
  assert.equal(r.applies, true);
  assert.equal(r.uncertain, true, 'should be flagged uncertain');
});
check('QRMP ceiling excludes a large business', () => {
  const big = { ...foodPvtLtd, turnoverRange: 'Above ₹100 Cr' };
  assert.equal(evaluateConditions(byId.gst_qrmp, big, scales).applies, false);
});
check('import clearance needs the import/export flag', () => {
  assert.equal(evaluateConditions(byId.fssai_import_clearance, foodPvtLtd, scales).applies, false);
  const importer = { ...foodPvtLtd, hasImportExport: true };
  assert.equal(evaluateConditions(byId.fssai_import_clearance, importer, scales).applies, true);
});
check('INC-20A applies within the grace window but not to an old company', () => {
  // Incorporated 2024, so two years old on the test date: still an open default.
  assert.equal(evaluateConditions(byId.mca_inc20a, foodPvtLtd, scales).applies, true);
  const old = { ...foodPvtLtd, yearOfIncorporation: '2015' };
  assert.equal(evaluateConditions(byId.mca_inc20a, old, scales).applies, false);
});
check('FoSTaC needs 10+ headcount', () => {
  assert.equal(evaluateConditions(byId.fssai_fostac_supervisor, foodPvtLtd, scales).applies, true);
  assert.equal(evaluateConditions(byId.fssai_fostac_supervisor, tinySoleProp, scales).applies, false);
});
check('HSN food rule is sector-gated', () => {
  assert.equal(evaluateConditions(byId.gst_hsn_food_rate, foodPvtLtd, scales).applies, true);
  const saasWithGst = { ...saasLlp, hasGST: true };
  assert.equal(evaluateConditions(byId.gst_hsn_food_rate, saasWithGst, scales).applies, false);
});

console.log('\nkeyword matching');
check('labelling circular matches the labelling rule', () => {
  const m = matchesPolicy(byId.fssai_labelling, policies[0]);
  assert.equal(m.matched, true);
  assert.ok(m.matchedKeywords.includes('labelling'));
  assert.equal(m.portalMatch, true);
});
check('HSN rate circular matches the food rate rule', () => {
  const m = matchesPolicy(byId.gst_hsn_food_rate, policies[1]);
  assert.equal(m.matched, true);
  assert.ok(m.matchedKeywords.some((k) => k.toLowerCase() === 'hsn'));
});
check('unrelated RBI circular matches NO rule in the whole rulebook', () => {
  // Regression: "internal audit for regional rural banks" used to fire the
  // FSSAI Schedule 4 rule on the bare keyword "audit".
  const hits = rulebook.rules
    .filter((r) => matchesPolicy(r, policies[2]).matched)
    .map((r) => r.id);
  assert.deepEqual(hits, [], `false positives: ${hits.join(', ')}`);
});
check('no rule fires on a single bare common word without corroboration', () => {
  const decoy = {
    id: 998,
    title: 'Guidelines on staff training and internal inspection procedures',
    summary: 'General administrative circular on office packaging of records.',
    portal: 'DoPT',
  };
  const hits = rulebook.rules
    .filter((r) => matchesPolicy(r, decoy).matched)
    .map((r) => r.id);
  assert.deepEqual(hits, [], `false positives: ${hits.join(', ')}`);
});
check('a CBIC rule does not fire on an FSSAI circular', () => {
  /* Regression. An FSSAI consultation paper on beverage standards contains
     "Food Products Standards", which matched the CBIC food-rate rule on the
     keyword "food product" and put a GST action on a food-standards
     document. Caught by the end-to-end run, not by keyword tests. */
  const fssaiPaper = {
    id: 900,
    title: 'Consultation paper on proposed amendments to standards for non-alcoholic beverages',
    summary: 'Draft amendments to the Food Products Standards and Food Additives Regulations for non-alcoholic carbonated beverages.',
    portal: 'FSSAI',
    category: 'Food Safety & Standards (FSSAI)',
  };
  const m = matchesPolicy(byId.gst_hsn_food_rate, fssaiPaper);
  assert.equal(m.matched, false, `matched on ${m.matchedKeywords}`);
  assert.equal(m.rejectedBy, 'different regulator');
});
check('an FSSAI rule does not fire on an MCA circular', () => {
  const mca = {
    id: 901,
    title: 'Filing of financial statements in Form AOC-4 for food manufacturing companies',
    summary: 'Companies shall file audited accounts. Packaging requirement disclosures apply.',
    portal: 'MCA',
  };
  for (const id of ['fssai_labelling', 'fssai_schedule4_hygiene', 'fssai_recall_plan']) {
    assert.equal(matchesPolicy(byId[id], mca).matched, false, id);
  }
});
check('CBIC rules still fire on GST-portal circulars, same regulator', () => {
  const gstPortal = {
    id: 902,
    title: 'Due date for FORM GSTR-3B extended',
    summary: 'Summary return relief.',
    portal: 'GST',
  };
  assert.equal(matchesPolicy(byId.gst_gstr3b, gstPortal).matched, true);
});
check('a relevant circular from an unexpected portal still matches', () => {
  // Corroboration by distinctive keyword rather than by portal.
  const p = {
    id: 997,
    title: 'Clarification on GSTR-3B late fee waiver',
    summary: 'Summary return relief measures.',
    portal: 'PIB',
  };
  assert.equal(matchesPolicy(byId.gst_gstr3b, p).matched, true);
});
check('word-boundary matching does not fire IRN on other words', () => {
  const decoy = { id: 999, title: 'Guidance on internal irrigation returns', portal: 'CBIC' };
  const m = matchesPolicy(byId.gst_einvoice, decoy);
  assert.equal(m.matched, false, `matched ${m.matchedKeywords}`);
});

console.log('\nfull run');
const items = generateChecklist(foodPvtLtd, policies, rulebook, TODAY);

check('generates a non-trivial checklist for a food Pvt Ltd', () => {
  assert.ok(items.length >= 15, `only ${items.length} items`);
});
check('includes statutory baseline items with no circular', () => {
  const baseline = items.filter((i) => i.policy_id === STATUTORY_BASELINE);
  assert.ok(baseline.length >= 12, `only ${baseline.length} baseline items`);
  assert.ok(baseline.every((i) => i.origin === 'statutory_calendar'));
});
check('includes circular-triggered items carrying their source', () => {
  const triggered = items.filter((i) => i.origin === 'circular');
  assert.ok(triggered.length >= 2, `only ${triggered.length} triggered items`);
  assert.ok(triggered.every((i) => i.source_url), 'every triggered item needs a source URL');
});
check('no duplicate (rule_id, policy_id) pairs', () => {
  const keys = items.map((i) => `${i.rule_id}::${i.policy_id}`);
  assert.equal(new Set(keys).size, keys.length);
});
check('no rule appears twice, once as baseline and once from a circular', () => {
  const counts = {};
  for (const i of items) counts[i.rule_id] = (counts[i.rule_id] ?? 0) + 1;
  const dupes = Object.entries(counts).filter(([, n]) => n > 1);
  // A rule may legitimately fire on two different circulars, but never as
  // both a statutory baseline and a circular-triggered item.
  for (const [ruleId] of dupes) {
    const forRule = items.filter((i) => i.rule_id === ruleId);
    const hasBaseline = forRule.some((i) => i.policy_id === STATUTORY_BASELINE);
    assert.ok(
      !hasBaseline,
      `${ruleId} has both a baseline and a circular item`,
    );
  }
});
check('an empty policies feed still yields the statutory calendar', () => {
  const bare = generateChecklist(foodPvtLtd, [], rulebook, TODAY);
  assert.ok(bare.length >= 12, `only ${bare.length} items with no circulars`);
});
check('every item has a resolvable due date or a stated reason', () => {
  for (const i of items) {
    assert.ok(i.due_date || i.due_basis, `${i.rule_id} has neither`);
  }
});
check('urgency escalates as a deadline approaches', () => {
  const soon = items.find((i) => i.days_until != null && i.days_until <= 7);
  if (soon) assert.ok(['high', 'critical'].includes(soon.urgency), soon.urgency);
});
check('a critical circular lifts the item urgency', () => {
  const hsn = items.find((i) => i.rule_id === 'gst_hsn_food_rate' && i.policy_id === 102);
  assert.ok(hsn, 'HSN item not generated');
  assert.equal(hsn.urgency, 'critical');
});
check('SaaS LLP gets a materially different checklist', () => {
  const llpItems = generateChecklist(saasLlp, policies, rulebook, TODAY);
  const llpRules = new Set(llpItems.map((i) => i.rule_id));
  assert.ok(llpRules.has('mca_llp_form11'), 'LLP should get Form 11');
  assert.ok(!llpRules.has('mca_mgt7'), 'LLP should not get MGT-7');
  assert.ok(!llpRules.has('fssai_labelling'), 'non-food should not get labelling');
});
check('sole proprietor gets the smallest checklist', () => {
  const sole = generateChecklist(tinySoleProp, policies, rulebook, TODAY);
  assert.ok(sole.length < items.length, 'sole prop should owe less than a Pvt Ltd');
  assert.ok(!sole.map((i) => i.rule_id).some((r) => r.startsWith('gst_')),
    'non-GST business should get no GST items');
});

console.log(`\n${pass} checks passed\n`);

// Print a sample of what the user would actually see.
console.log('sample checklist for a Maharashtra food Pvt Ltd, 20-49 staff, 5-20 Cr:\n');
for (const i of items
  .filter((x) => x.due_date)
  .sort((a, b) => a.due_date.localeCompare(b.due_date))
  .slice(0, 12)) {
  const flag = i.threshold_uncertain ? ' [threshold uncertain]' : '';
  console.log(
    `  ${i.due_date}  ${i.urgency.toUpperCase().padEnd(8)} ${i.source_body.padEnd(6)} ${i.title}${flag}`,
  );
}
console.log();
