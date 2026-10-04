/* ============================================================================
   dueDates.js  —  statutory due-date resolution
   ============================================================================
   Each rule in the rulebook carries a `due` descriptor. This module turns
   that descriptor plus the local profile into a concrete ISO date. Kept
   separate from the matching logic so it can be unit-tested on its own.
   ========================================================================= */

const iso = (d) => d.toISOString().slice(0, 10);

/** Next occurrence of month/day (1-indexed month) at or after `from`. */
function nextAnnual(from, month, day) {
  const candidate = new Date(Date.UTC(from.getUTCFullYear(), month - 1, day));
  if (candidate >= from) return candidate;
  return new Date(Date.UTC(from.getUTCFullYear() + 1, month - 1, day));
}

/** Next occurrence of a given day-of-month at or after `from`. */
function nextMonthly(from, day) {
  const candidate = new Date(
    Date.UTC(from.getUTCFullYear(), from.getUTCMonth(), day),
  );
  if (candidate >= from) return candidate;
  return new Date(Date.UTC(from.getUTCFullYear(), from.getUTCMonth() + 1, day));
}

function addDays(date, days) {
  const d = new Date(date.getTime());
  d.setUTCDate(d.getUTCDate() + days);
  return d;
}

/**
 * Resolves a rule's due date.
 *
 * @param {object} due      the rule's `due` descriptor
 * @param {object} ctx      { profile, policy, today }
 * @returns {{date: string|null, basis: string}}
 */
export function resolveDueDate(due, ctx) {
  const today = ctx.today ?? new Date();
  const utcToday = new Date(
    Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate()),
  );

  switch (due.type) {
    case 'fixed_annual':
      return {
        date: iso(nextAnnual(utcToday, due.month, due.day)),
        basis: 'Statutory annual deadline',
      };

    case 'monthly_day':
      return {
        date: iso(nextMonthly(utcToday, due.day)),
        basis: `Monthly, due on the ${due.day}th`,
      };

    case 'quarterly_day': {
      // Quarter ends Mar/Jun/Sep/Dec; filing falls `day` days into the
      // following month.
      const quarterEndMonths = [3, 6, 9, 12];
      for (const qm of quarterEndMonths) {
        const candidate = new Date(
          Date.UTC(utcToday.getUTCFullYear(), qm, due.day),
        );
        if (candidate >= utcToday) {
          return { date: iso(candidate), basis: 'Quarterly filing deadline' };
        }
      }
      return {
        date: iso(new Date(Date.UTC(utcToday.getUTCFullYear() + 1, 3, due.day))),
        basis: 'Quarterly filing deadline',
      };
    }

    case 'half_yearly': {
      const options = due.dates
        .map(([m, d]) => nextAnnual(utcToday, m, d))
        .sort((a, b) => a - b);
      return { date: iso(options[0]), basis: 'Half-yearly deadline' };
    }

    case 'days_from_policy': {
      const published = ctx.policy?.published_at || ctx.policy?.scraped_at;
      const anchor = published ? new Date(published) : utcToday;
      const target = addDays(anchor, due.days);
      return {
        date: iso(target > utcToday ? target : addDays(utcToday, 7)),
        basis: `${due.days} days from the circular date`,
      };
    }

    case 'days_from_incorporation': {
      const year = Number(ctx.profile?.yearOfIncorporation);
      if (!year || Number.isNaN(year)) return { date: null, basis: 'Unknown' };
      // Only the year is collected, so anchor to 1 April of that year, the
      // start of the Indian financial year. Deliberately conservative.
      const anchor = new Date(Date.UTC(year, 3, 1));
      return {
        date: iso(addDays(anchor, due.days)),
        basis: `${due.days} days from incorporation (year-level estimate)`,
      };
    }

    case 'days_from_agm': {
      // The AGM date is not collected. Fall back to the statutory outer
      // limit the rulebook supplies.
      return {
        date: iso(nextAnnual(utcToday, due.default_month, due.default_day)),
        basis: `${due.days} days from the AGM (outer statutory limit shown)`,
      };
    }

    case 'days_before_licence_expiry': {
      const expiry = ctx.profile?.fssaiLicenceExpiry;
      if (!expiry) {
        return {
          date: null,
          basis: 'Add your FSSAI licence expiry date to calculate this',
        };
      }
      return {
        date: iso(addDays(new Date(expiry), -due.days)),
        basis: `${due.days} days before licence expiry`,
      };
    }

    default:
      return { date: null, basis: 'Unknown' };
  }
}

/** Whole days from today until `isoDate`; null when there is no date. */
export function daysUntil(isoDate, today = new Date()) {
  if (!isoDate) return null;
  const target = new Date(`${isoDate}T00:00:00Z`);
  const base = new Date(
    Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate()),
  );
  return Math.round((target - base) / 86400000);
}
