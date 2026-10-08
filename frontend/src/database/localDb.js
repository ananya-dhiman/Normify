/* ============================================================================
   localDb.js  —  Normify local-first data store
   ============================================================================
   Every piece of user-identifying data in Normify lives here, in IndexedDB,
   on the user's own device. Nothing in this file makes a network call, and
   nothing that reads from `profile` may be passed to the server except
   through the allowlist in api/llmService.js.

   Tables
     profile    the company profile from onboarding (exactly one row)
     checklist  generated compliance actions and their local state
     policies   cache of the public policies feed from the server
     rules      cache of the public rulebook from the server
     settings   key/value app state (last sync, email opt-in, etc.)

   The `policies` and `rules` tables hold public government data only. They
   are cached locally so the app works offline, not because they are private.
   ========================================================================= */

import Dexie from 'dexie';

export const db = new Dexie('NormifyLocal');

db.version(1).stores({
  profile: '++id, company_type, state, industry',
  // &[rule_id+policy_id] is a compound unique index: it is what makes a
  // rule-engine re-run idempotent instead of duplicating every item.
  checklist: '++id, &[rule_id+policy_id], rule_id, policy_id, status, due_date, urgency, category',
  policies: 'id, category, urgency, portal, published_at',
  rules: 'id, category, source_body',
  settings: 'key',
});

/* ------------------------------------------------------------------ profile */

/** Returns the single profile row, or null if onboarding has not run. */
export async function getProfile() {
  const rows = await db.profile.toArray();
  return rows.length ? rows[0] : null;
}

/** Has the user completed onboarding on this device? */
export async function hasProfile() {
  return (await db.profile.count()) > 0;
}

/**
 * Writes the profile, replacing any existing one. Onboarding collects
 * brackets rather than exact figures, so this is the whole of what Normify
 * ever knows about the company, and all of it stays on this device.
 */
/**
 * A stable identity for "which company is this".
 *
 * CIN and GSTIN are the real identifiers; the name is the fallback for a
 * business that has neither yet. Lowercased and trimmed so that casing or a
 * stray space does not read as a different company.
 */
export function profileIdentity(profile) {
  if (!profile) return null;
  const key = profile.cin || profile.gstin || profile.companyName || '';
  return key.trim().toLowerCase() || null;
}

export async function saveProfile(profile) {
  const previous = await getProfile();
  const changedCompany =
    previous && profileIdentity(previous) !== profileIdentity(profile);

  return db.transaction('rw', db.profile, db.checklist, async () => {
    // Replacing the profile with a DIFFERENT company must not inherit the
    // previous company's checklist state. Items are keyed by rule and
    // circular, not by company, and the engine deliberately preserves
    // status on re-run so that editing your own profile does not wipe what
    // you have ticked off. That is correct for an edit and wrong for a
    // replacement: without this, a newly onboarded business was told its
    // annual return was already filed, because the previous owner of this
    // browser had marked it done.
    if (changedCompany) {
      await db.checklist.clear();
    }
    await db.profile.clear();
    return db.profile.add({ ...profile, updated_at: new Date().toISOString() });
  });
}

/** Patches individual profile fields, preserving the rest. */
export async function updateProfile(patch) {
  const current = await getProfile();
  if (!current) throw new Error('No profile to update');
  const next = { ...current, ...patch, updated_at: new Date().toISOString() };
  await db.profile.put(next);
  return next;
}

/* ---------------------------------------------------------------- checklist */

/**
 * Inserts generated items without disturbing local state on items the user
 * has already acted on. The compound unique index on (rule_id, policy_id)
 * means a re-run updates the derived fields and leaves `status` alone.
 */
export async function upsertChecklistItems(items) {
  if (!items.length) return { added: 0, refreshed: 0 };
  let added = 0;
  let refreshed = 0;

  await db.transaction('rw', db.checklist, async () => {
    for (const item of items) {
      const existing = await db.checklist
        .where('[rule_id+policy_id]')
        .equals([item.rule_id, item.policy_id])
        .first();

      if (existing) {
        // Refresh the derived fields; never overwrite user state.
        await db.checklist.update(existing.id, {
          title: item.title,
          due_date: item.due_date,
          urgency: item.urgency,
          action: item.action,
          penalty: item.penalty,
          citation: item.citation,
          source_title: item.source_title,
          source_url: item.source_url,
          source_date: item.source_date,
          obligation: item.obligation,
          // An item that a previous run marked not_applicable but which now
          // matches again returns to pending.
          status: existing.status === 'not_applicable' ? 'pending' : existing.status,
        });
        refreshed += 1;
      } else {
        await db.checklist.add({
          ...item,
          status: 'pending',
          created_at: new Date().toISOString(),
          completed_at: null,
        });
        added += 1;
      }
    }
  });

  return { added, refreshed };
}

export async function getChecklist({ status, urgency, category } = {}) {
  let items = await db.checklist.toArray();
  if (status) items = items.filter((i) => i.status === status);
  if (urgency) items = items.filter((i) => i.urgency === urgency);
  if (category) items = items.filter((i) => i.category === category);
  return items.sort((a, b) => {
    // Undated items sort last, otherwise soonest first.
    if (!a.due_date) return 1;
    if (!b.due_date) return -1;
    return a.due_date.localeCompare(b.due_date);
  });
}

export async function setChecklistStatus(id, status) {
  return db.checklist.update(id, {
    status,
    completed_at: status === 'completed' ? new Date().toISOString() : null,
  });
}

/**
 * Soft-deletes items whose rule no longer matches the profile. The technical
 * study calls for stale items to become not_applicable rather than vanish,
 * so the user can see that an obligation stopped applying.
 */
export async function markStaleItems(liveKeys) {
  const live = new Set(liveKeys.map(([r, p]) => `${r}::${p}`));
  const all = await db.checklist.toArray();
  const stale = all.filter(
    (i) => i.status === 'pending' && !live.has(`${i.rule_id}::${i.policy_id}`),
  );
  await Promise.all(
    stale.map((i) => db.checklist.update(i.id, { status: 'not_applicable' })),
  );
  return stale.length;
}

/** Caches a context-specific AI summary against a checklist item. */
export async function saveItemSummary(id, summary) {
  return db.checklist.update(id, {
    ai_summary: summary,
    ai_summary_at: new Date().toISOString(),
  });
}

/* --------------------------------------------------------- public data cache */

export async function cachePolicies(policies) {
  await db.policies.bulkPut(policies);
  await setSetting('policies_synced_at', new Date().toISOString());
  return policies.length;
}

export async function getCachedPolicies() {
  return db.policies.toArray();
}

export async function cacheRules(rulebook) {
  await db.rules.bulkPut(rulebook.rules ?? []);
  await setSetting('rulebook_meta', {
    version: rulebook.version,
    vertical: rulebook.vertical,
    bracket_scales: rulebook.bracket_scales,
    synced_at: new Date().toISOString(),
  });
  return (rulebook.rules ?? []).length;
}

export async function getCachedRulebook() {
  const rules = await db.rules.toArray();
  const meta = await getSetting('rulebook_meta');
  return { rules, ...(meta ?? {}) };
}

/* ----------------------------------------------------------------- settings */

export async function getSetting(key, fallback = null) {
  const row = await db.settings.get(key);
  return row ? row.value : fallback;
}

export async function setSetting(key, value) {
  return db.settings.put({ key, value });
}

/* ------------------------------------------------------------------ utility */

/**
 * Wipes every trace of the user from this device. Because nothing was ever
 * sent to the server, this is a complete and verifiable deletion, which is
 * the practical payoff of the local-first design.
 */
export async function eraseAllLocalData() {
  await db.transaction(
    'rw',
    [db.profile, db.checklist, db.policies, db.rules, db.settings],
    async () => {
      await Promise.all([
        db.profile.clear(),
        db.checklist.clear(),
        db.policies.clear(),
        db.rules.clear(),
        db.settings.clear(),
      ]);
    },
  );
}

/**
 * Exports profile and checklist as a plain object for the multi-device
 * transfer flow described in the technical study. Encryption is applied by
 * the caller before this ever touches disk.
 */
export async function exportLocalData() {
  return {
    exported_at: new Date().toISOString(),
    schema_version: 1,
    profile: await getProfile(),
    checklist: await db.checklist.toArray(),
  };
}

export async function importLocalData(payload) {
  if (payload?.schema_version !== 1) {
    throw new Error('Unsupported export format');
  }
  await db.transaction('rw', [db.profile, db.checklist], async () => {
    await db.profile.clear();
    await db.checklist.clear();
    if (payload.profile) await db.profile.add(payload.profile);
    if (payload.checklist?.length) {
      // Drop the old primary keys so Dexie reassigns them cleanly.
      await db.checklist.bulkAdd(
        payload.checklist.map(({ id, ...rest }) => rest),
      );
    }
  });
}

export default db;