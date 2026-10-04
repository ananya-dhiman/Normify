/* ============================================================================
   useLocalCompliance.js  —  one read path for every page
   ============================================================================
   The dashboard, checklist and profile pages all need the same things: the
   profile, the generated checklist, the cached circulars, and the ability to
   mark an item done or refresh from the server. Centralising that here keeps
   the pages presentational and means the IndexedDB access pattern exists in
   one place rather than three.
   ========================================================================= */

import { useCallback, useEffect, useMemo, useState } from 'react';

import {
  getProfile,
  getChecklist,
  getCachedPolicies,
  setChecklistStatus,
  saveItemSummary,
} from '../database/localDb.js';
import { syncPublicData, getLastSync } from '../services/sync.js';
import { explainChecklistItem, previewOutbound } from '../api/llmService.js';
import { fetchPolicy } from '../api/client.js';
import { daysUntil } from '../engine/dueDates.js';

export function useLocalCompliance() {
  const [profile, setProfile] = useState(null);
  const [checklist, setChecklist] = useState([]);
  const [policies, setPolicies] = useState([]);
  const [lastSync, setLastSync] = useState(null);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [syncStatus, setSyncStatus] = useState('');
  const [offline, setOffline] = useState(false);
  const [error, setError] = useState(null);

  const reload = useCallback(async () => {
    const [p, c, pol, ls] = await Promise.all([
      getProfile(),
      getChecklist(),
      getCachedPolicies(),
      getLastSync(),
    ]);
    setProfile(p);
    // Recompute days remaining on every read: a checklist item generated
    // last week has a stale days_until, and showing "3 days left" when the
    // deadline has passed is worse than showing nothing.
    setChecklist(
      c.map((item) => ({
        ...item,
        days_until: daysUntil(item.due_date),
        overdue: item.due_date ? daysUntil(item.due_date) < 0 : false,
      })),
    );
    setPolicies(pol);
    setLastSync(ls);
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        await reload();
      } catch (err) {
        if (!cancelled) setError(err.message);
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [reload]);

  /** Refresh public data and re-run the engine on this device. */
  const refresh = useCallback(async () => {
    setSyncing(true);
    setError(null);
    try {
      const report = await syncPublicData(setSyncStatus);
      await reload();
      setOffline(Boolean(report.offline));
      if (report.error) setError(report.error);
      return report;
    } catch (err) {
      setError(err.message);
      return { error: err.message };
    } finally {
      setSyncing(false);
      setSyncStatus('');
    }
  }, [reload]);

  const markStatus = useCallback(
    async (id, status) => {
      await setChecklistStatus(id, status);
      await reload();
    },
    [reload],
  );

  /**
   * Requests a context-specific summary. Fetches the source circular's full
   * text first when the item came from one, so the model has the document
   * rather than just its title.
   */
  const explain = useCallback(
    async (item) => {
      let circularText = '';
      if (item.policy_id) {
        try {
          const full = await fetchPolicy(item.policy_id);
          circularText = full.raw_text ?? full.summary ?? '';
        } catch {
          const cached = policies.find((p) => p.id === item.policy_id);
          circularText = cached?.summary ?? '';
        }
      }
      const summary = await explainChecklistItem(item, { circularText });
      await reload();
      return summary;
    },
    [policies, reload],
  );

  /** Exactly what an explain call would transmit, for the disclosure panel. */
  const inspectOutbound = useCallback(
    async (item) => previewOutbound(item, { profile }),
    [profile],
  );

  /* -------------------------------------------------------------- derived */

  const stats = useMemo(() => {
    const pending = checklist.filter((i) => i.status === 'pending');
    const completed = checklist.filter((i) => i.status === 'completed');
    const overdue = pending.filter((i) => i.overdue);
    const dueThisWeek = pending.filter(
      (i) => i.days_until != null && i.days_until >= 0 && i.days_until <= 7,
    );
    return {
      pending: pending.length,
      completed: completed.length,
      overdue: overdue.length,
      dueThisWeek: dueThisWeek.length,
      circulars: policies.length,
      total: checklist.length,
      notApplicable: checklist.filter((i) => i.status === 'not_applicable').length,
      completionRate: checklist.length
        ? Math.round((completed.length / (pending.length + completed.length || 1)) * 100)
        : 0,
    };
  }, [checklist, policies]);

  /*
     Ordered by how close the deadline is in either direction, not by the
     signed day count. Sorting ascending put a one-time filing that was 712
     days overdue above a return due tomorrow, which is backwards: the
     ancient default is real but it is not what needs doing today, whereas
     the return genuinely does.
  */
  const urgentItems = useMemo(
    () =>
      checklist
        .filter(
          (i) =>
            i.status === 'pending' &&
            (i.overdue || ['high', 'critical'].includes(i.urgency)),
        )
        .sort((a, b) => {
          const proximity = (i) =>
            i.days_until == null ? 99999 : Math.abs(i.days_until);
          return proximity(a) - proximity(b);
        })
        .slice(0, 4),
    [checklist],
  );

  const timeline = useMemo(
    () =>
      checklist
        .filter((i) => i.status === 'pending' && i.due_date)
        .sort((a, b) => a.due_date.localeCompare(b.due_date))
        .slice(0, 6),
    [checklist],
  );

  const recentCirculars = useMemo(
    () =>
      [...policies]
        .sort((a, b) =>
          String(b.published_at ?? b.scraped_at ?? '').localeCompare(
            String(a.published_at ?? a.scraped_at ?? ''),
          ),
        )
        .slice(0, 6),
    [policies],
  );

  return {
    profile,
    checklist,
    policies,
    stats,
    urgentItems,
    timeline,
    recentCirculars,
    lastSync,
    loading,
    syncing,
    syncStatus,
    offline,
    error,
    reload,
    refresh,
    markStatus,
    explain,
    inspectOutbound,
    saveItemSummary,
  };
}

export default useLocalCompliance;
