/* Node test for the outbound privacy boundary.
   Run from frontend/:  node src/api/privacy.test.mjs                  */

import assert from 'node:assert';

const {
  projectProfile,
  assertNoIdentifiers,
  describeOutboundPayload,
  PrivacyViolationError,
  ALLOWED_PROFILE_FIELDS,
  FORBIDDEN_PROFILE_FIELDS,
} = await import('./privacy.js');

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

/** A realistic profile with every identifying field populated. */
const profile = {
  fullName: 'Aditi Agrawal',
  email: 'aditi@sharmafoods.in',
  companyName: 'Sharma Foods Pvt Ltd',
  companyType: 'Private Limited (Pvt Ltd)',
  cin: 'U15490MH2024PTC123456',
  gstin: '27AABCS1429B1ZX',
  pan: 'AABCS1429B',
  fssaiLicenceNumber: '11524003000123',
  state: 'Maharashtra',
  yearOfIncorporation: '2024',
  industry: 'Food & Beverage / Restaurant',
  employeeRange: '20–49',
  turnoverRange: '₹5 Cr – ₹20 Cr',
  hasGST: true,
  hasFSSAI: true,
  hasImportExport: false,
};

console.log('\nprojection');
check('projects only allowlisted fields', () => {
  const p = projectProfile(profile);
  assert.deepEqual(Object.keys(p).sort(), [...ALLOWED_PROFILE_FIELDS].sort());
});
check('projection contains no forbidden field', () => {
  const p = projectProfile(profile);
  for (const f of FORBIDDEN_PROFILE_FIELDS) {
    assert.ok(!(f in p), `${f} leaked into the projection`);
  }
});
check('turnover bracket is withheld even though the engine uses it', () => {
  assert.ok(!('turnoverRange' in projectProfile(profile)));
});
check('a field added to the profile later is excluded by default', () => {
  const extended = { ...profile, bankAccountName: 'Sharma Foods Current A/C' };
  const p = projectProfile(extended);
  assert.ok(!('bankAccountName' in p), 'new field must not be sent');
});
check('projection drops empty values rather than sending blanks', () => {
  const sparse = { companyType: 'Sole Proprietorship', state: '', industry: null };
  const p = projectProfile(sparse);
  assert.deepEqual(Object.keys(p), ['companyType']);
});

console.log('\nverification: leaks are blocked');
const throwsPrivacy = (fn, expectKind) => {
  assert.throws(fn, (e) => {
    assert.ok(e instanceof PrivacyViolationError, `got ${e.name}`);
    if (expectKind) assert.equal(e.detail.kind, expectKind);
    return true;
  });
};

check('blocks a payload containing the company name', () => {
  throwsPrivacy(
    () => assertNoIdentifiers(
      'Summarise this for Sharma Foods Pvt Ltd',
      profile,
      'Summarise this for Sharma Foods Pvt Ltd',
    ),
    'profile_value_leak',
  );
});
check('blocks a payload containing the CIN', () => {
  throwsPrivacy(() => assertNoIdentifiers(
    `{"prompt":"entity U15490MH2024PTC123456 asks"}`, profile, 'entity U15490MH2024PTC123456 asks',
  ));
});
check('blocks a payload containing the GSTIN', () => {
  throwsPrivacy(() => assertNoIdentifiers(
    '27AABCS1429B1ZX filing query', profile, '27AABCS1429B1ZX filing query',
  ));
});
check('blocks a payload containing the user email', () => {
  throwsPrivacy(() => assertNoIdentifiers(
    'reply to aditi@sharmafoods.in', profile, 'reply to aditi@sharmafoods.in',
  ));
});
check('blocks the exact turnover bracket', () => {
  throwsPrivacy(() => assertNoIdentifiers(
    'turnover is ₹5 Cr – ₹20 Cr', profile, 'turnover is ₹5 Cr – ₹20 Cr',
  ));
});
check('blocks the FSSAI licence number', () => {
  throwsPrivacy(() => assertNoIdentifiers(
    'licence 11524003000123', profile, 'licence 11524003000123',
  ));
});
check('is case-insensitive about the company name', () => {
  throwsPrivacy(() => assertNoIdentifiers(
    'for SHARMA FOODS PVT LTD', profile, 'for SHARMA FOODS PVT LTD',
  ));
});
check('blocks an identifier-shaped string we generated ourselves', () => {
  // Not this user's GSTIN, but still an identifier in Normify-authored text.
  throwsPrivacy(
    () => assertNoIdentifiers('ref 29AAAAA0000A1Z5', profile, 'ref 29AAAAA0000A1Z5'),
    'identifier_pattern',
  );
});
check('blocks a director name passed as an array', () => {
  const withDirectors = { ...profile, directorNames: ['Rakesh Sharma', 'Meera Sharma'] };
  throwsPrivacy(() => assertNoIdentifiers(
    'director Rakesh Sharma', withDirectors, 'director Rakesh Sharma',
  ));
});

console.log('\nverification: legitimate payloads pass');
const cleanPrompt = [
  'You are a compliance analyst writing for an Indian business.',
  'Entity type: Private Limited (Pvt Ltd)',
  'Sector: Food & Beverage / Restaurant',
  'State of registration: Maharashtra',
  'Headcount band: 20–49',
  'GST registered: yes',
  'Holds an FSSAI licence: yes',
  'Obligation under review: File GSTR-3B summary return and pay tax',
  'Regulator: CBIC',
].join('\n');

check('an allowlisted prompt passes', () => {
  assert.equal(assertNoIdentifiers(JSON.stringify({ prompt: cleanPrompt }), profile, cleanPrompt), true);
});
check('state and sector are allowed through, being categories not identity', () => {
  assert.ok(cleanPrompt.includes('Maharashtra'));
  assert.ok(cleanPrompt.includes('Food & Beverage'));
  assert.doesNotThrow(() => assertNoIdentifiers(cleanPrompt, profile, cleanPrompt));
});
check('a public circular quoting an example GSTIN is not treated as a leak', () => {
  // Government circulars do contain specimen identifiers. Blocking those
  // would make the feature unusable without protecting anyone, so pattern
  // checks apply only to text Normify authored.
  const circular =
    'Illustration: a supplier bearing GSTIN 29AAAAA0000A1Z5 shall report ...';
  const payload = `${cleanPrompt}\n\nSource circular text:\n${circular}`;
  assert.doesNotThrow(() =>
    assertNoIdentifiers(payload, profile, cleanPrompt),
  );
});
check('the incorporation year does not block a prompt containing a date', () => {
  /* Regression. yearOfIncorporation ("2024") was scanned for by value, so a
     checklist item whose due date fell in 2024 tripped the guard and no
     summary could ever be generated for it. The field is still excluded from
     the projection; only the value-collision scan skips it. */
  const prompt = [
    'Obligation under review: File INC-20A declaration of commencement of business',
    'Statutory basis: Section 10A, Companies Act 2013',
    'Due date: 2024-09-28 (180 days from incorporation)',
  ].join('\n');
  assert.doesNotThrow(() => assertNoIdentifiers(prompt, profile, prompt));
});
check('the incorporation year is still never sent deliberately', () => {
  assert.ok(!('yearOfIncorporation' in projectProfile(profile)));
  assert.ok(describeOutboundPayload(profile).withheld.includes('yearOfIncorporation'));
});
check('a statute year in a citation does not block the request', () => {
  const p2 = { ...profile, yearOfIncorporation: '2017' };
  const prompt = 'Statutory basis: Section 39, CGST Act 2017';
  assert.doesNotThrow(() => assertNoIdentifiers(prompt, p2, prompt));
});
check('long numeric identifiers are still blocked by value', () => {
  // The FSSAI licence number is 14 digits, well past the numeric cutoff.
  throwsPrivacy(() => assertNoIdentifiers(
    'licence 11524003000123 renewal', profile, 'licence 11524003000123 renewal',
  ));
});
check('short forbidden values do not cause spurious blocks', () => {
  // A two-character company name would otherwise match half the alphabet.
  const odd = { ...profile, companyName: 'Om' };
  assert.doesNotThrow(() => assertNoIdentifiers(
    'Omnibus circular on compliance', odd, 'Omnibus circular on compliance',
  ));
});

console.log('\nuser-facing disclosure');
check('describeOutboundPayload lists what is sent and what is withheld', () => {
  const d = describeOutboundPayload(profile);
  const sentFields = d.sent.map((s) => s.field);
  assert.ok(sentFields.includes('companyType'));
  assert.ok(sentFields.includes('state'));
  assert.ok(!sentFields.includes('companyName'));
  assert.ok(d.withheld.includes('companyName'));
  assert.ok(d.withheld.includes('cin'));
  assert.ok(d.withheld.includes('gstin'));
  assert.ok(d.withheld.includes('turnoverRange'));
});
check('booleans are rendered readably for display', () => {
  const d = describeOutboundPayload(profile);
  const gst = d.sent.find((s) => s.field === 'hasGST');
  assert.equal(gst.value, 'yes');
});

console.log(`\n${pass} checks passed\n`);
console.log('exact payload sent to the server for one checklist item:\n');
console.log(cleanPrompt.split('\n').map((l) => `  | ${l}`).join('\n'));
console.log('\nwithheld from every request:');
console.log(`  ${describeOutboundPayload(profile).withheld.join(', ')}\n`);
