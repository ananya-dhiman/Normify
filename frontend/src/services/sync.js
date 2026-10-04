/* ============================================================================
   sync.js  —  refresh public data, then re-run the engine locally
   ============================================================================
   The one place that co-ordinates "fetch public data from the server" with
   "regenerate the checklist on this device". Both onboarding and the
   dashboard call it, so the ordering and the offline behaviour are defined
   once rather than duplicated per page.

   The order matters: public data is fetched first and cached, then the
   engine runs against the cache. If the network is unavailable the engine
   still runs against whatever was cached previously, so the app degrades to
   read-only rather than breaking. That is the practical payoff of keeping
   the profile and the engine on the device.
   ========================================================================= */

import { fetchPolicies, fetchRulebook, checkHealth } from '../api/client.js';
import {
  cachePolicies,
  cacheRules,
  getCachedPolicies,
  getCachedRulebook,
  getSetting,
  setSetting,
} from '../database/localDb.js';
import { runRuleEngine } from '../engine/ruleEngine.js';

/**
 * @param {(msg: string) => void} [onProgress]  status text for the UI
 * @returns {Promise<object>} a report the caller can display
 */
export async function syncPublicData(onProgress = () => {}) {
  const report = {
    online: false,
    offline: false,
    policiesFetched: 0,
    rulesFetched: 0,
    usedCache: false,
    engine: null,
    error: null,
  };

  onProgress('Checking for regulatory updates');
  const health = await checkHealth();
  report.online = health.online;

  let policies = [];
  let rulebook = { rules: [] };

  if (health.online) {
    try {
      onProgress('Downloading the public circulars feed');
      policies = await fetchPolicies({ limit: 200 });
      await cachePolicies(policies);
      report.policiesFetched = policies.length;

      onProgress('Downloading the compliance rulebook');
      rulebook = await fetchRulebook();
      await cacheRules(rulebook);
      report.rulesFetched = rulebook.rules?.length ?? 0;
    } catch (err) {
      report.error = err.message;
      report.online = false;
    }
  }

  // Offline, or the fetch failed part-way: fall back to the local cache.
  if (!report.online || !policies.length || !rulebook.rules?.length) {
    onProgress('Working from locally cached data');
    const cachedPolicies = await getCachedPolicies();
    const cachedRulebook = await getCachedRulebook();
    if (cachedPolicies.length) {
      policies = cachedPolicies;
      report.usedCache = true;
    }
    if (cachedRulebook.rules?.length) {
      rulebook = cachedRulebook;
      report.usedCache = true;
    }
  }

  report.offline = !report.online;

  if (!rulebook.rules?.length) {
    report.error =
      report.error ??
      'No rulebook available. Start the backend and reload to download it.';
    return report;
  }

  onProgress('Matching rules against your profile on this device');
  report.engine = await runRuleEngine({ policies, rulebook });

  await setSetting('last_sync', {
    at: new Date().toISOString(),
    online: report.online,
    policies: policies.length,
  });

  return report;
}

/** When did this device last refresh public data? */
export async function getLastSync() {
  return getSetting('last_sync');
}
