/**
 * Date utility functions for LeadFlow CRM
 */

// Format a date object or string into YYYY-MM-DD
export function toISODateString(dateInput) {
  if (!dateInput) return '';
  if (typeof dateInput === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(dateInput.trim())) {
    return dateInput.trim();
  }
  const d = new Date(dateInput);
  if (isNaN(d.getTime())) return '';
  const year = d.getFullYear();
  const month = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

// Get today's date in YYYY-MM-DD using local time
export function getTodayString() {
  return toISODateString(new Date());
}

// Get a date string offset by N days from today
export function getRelativeDate(offsetDays = 0) {
  const d = new Date();
  d.setDate(d.getDate() + offsetDays);
  return toISODateString(d);
}

// Format date for display (e.g., "Nov 20, 2026")
export function formatDisplayDate(dateInput) {
  if (!dateInput) return '—';
  // Parse YYYY-MM-DD explicitly to prevent UTC timezone shift
  if (typeof dateInput === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(dateInput)) {
    const [year, month, day] = dateInput.split('-').map(Number);
    const dateObj = new Date(year, month - 1, day);
    return dateObj.toLocaleDateString('en-US', {
      month: 'short',
      day: 'numeric',
      year: 'numeric'
    });
  }
  const d = new Date(dateInput);
  if (isNaN(d.getTime())) return String(dateInput);
  return d.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric'
  });
}

// Format full header date (e.g., "Thursday, November 20, 2026")
export function formatHeaderDate(dateInput = new Date()) {
  const d = new Date(dateInput);
  return d.toLocaleDateString('en-US', {
    weekday: 'long',
    month: 'short',
    day: 'numeric',
    year: 'numeric'
  });
}

/**
 * Calculate follow-up status relative to current date
 * Returns: { status: 'overdue' | 'today' | 'upcoming', diffDays: number, label: string }
 */
export function getFollowUpStatus(followUpDate) {
  if (!followUpDate) {
    return { status: 'none', diffDays: 0, label: 'No date set' };
  }

  const todayStr = getTodayString();
  const targetStr = toISODateString(followUpDate);

  // Compare date strings directly YYYY-MM-DD
  if (targetStr < todayStr) {
    // Calculate how many days overdue
    const [tY, tM, tD] = todayStr.split('-').map(Number);
    const [fY, fM, fD] = targetStr.split('-').map(Number);
    const today = new Date(tY, tM - 1, tD);
    const target = new Date(fY, fM - 1, fD);
    const diffTime = today.getTime() - target.getTime();
    const diffDays = Math.max(1, Math.round(diffTime / (1000 * 60 * 60 * 24)));
    return {
      status: 'overdue',
      diffDays,
      label: diffDays === 1 ? '1 day overdue' : `${diffDays} days overdue`
    };
  } else if (targetStr === todayStr) {
    return {
      status: 'today',
      diffDays: 0,
      label: 'Due today'
    };
  } else {
    // Calculate days upcoming
    const [tY, tM, tD] = todayStr.split('-').map(Number);
    const [fY, fM, fD] = targetStr.split('-').map(Number);
    const today = new Date(tY, tM - 1, tD);
    const target = new Date(fY, fM - 1, fD);
    const diffTime = target.getTime() - today.getTime();
    const diffDays = Math.max(1, Math.round(diffTime / (1000 * 60 * 60 * 24)));
    return {
      status: 'upcoming',
      diffDays,
      label: diffDays === 1 ? 'Tomorrow' : `In ${diffDays} days`
    };
  }
}

const KOLKATA_TIMEZONE = 'Asia/Kolkata';

/**
 * Convert a Date or timestamp string to YYYY-MM-DD in Asia/Kolkata timezone.
 */
export function toKolkataDateString(dateInput) {
  if (!dateInput) return '';
  let d;
  if (dateInput instanceof Date) {
    d = dateInput;
  } else if (typeof dateInput === 'string') {
    const trimmed = dateInput.trim();
    // Backend returns naive UTC ISO strings like "2026-11-23T14:51:26.678009"
    const hasTz = /[zZ]$|[+-]\d{2}:\d{2}$/.test(trimmed);
    d = new Date(hasTz ? trimmed : `${trimmed}Z`);
  } else {
    d = new Date(dateInput);
  }
  if (isNaN(d.getTime())) return '';

  try {
    return new Intl.DateTimeFormat('en-CA', {
      timeZone: KOLKATA_TIMEZONE,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit'
    }).format(d);
  } catch {
    return toISODateString(d);
  }
}

function addDaysToYMD(ymd, days) {
  const [y, m, d] = ymd.split('-').map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d + days));
  return dt.toISOString().slice(0, 10);
}

function formatYMDShort(ymd, includeYear = false) {
  const [y, m, d] = ymd.split('-').map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d));
  return dt.toLocaleDateString('en-US', {
    timeZone: 'UTC',
    month: 'short',
    day: 'numeric',
    ...(includeYear ? { year: 'numeric' } : {})
  });
}

/**
 * Get Asia/Kolkata Monday-to-Sunday bounds for 'this_week', 'last_week', or 'all_time'.
 */
export function getKolkataPeriodBounds(period = 'this_week', refDate = new Date()) {
  if (period === 'all_time') {
    return {
      period: 'all_time',
      periodLabel: 'All Time',
      dateRangeLabel: 'All available records',
      startDate: null,
      endDate: null
    };
  }

  const todayYMD = toKolkataDateString(refDate);
  const [y, m, d] = todayYMD.split('-').map(Number);
  const utcDay = new Date(Date.UTC(y, m - 1, d)).getUTCDay(); // 0=Sun..6=Sat
  const daysFromMonday = (utcDay + 6) % 7;
  const thisMonday = addDaysToYMD(todayYMD, -daysFromMonday);

  const startDate = period === 'last_week' ? addDaysToYMD(thisMonday, -7) : thisMonday;
  const endDate = addDaysToYMD(startDate, 6);
  const sameYear = startDate.slice(0, 4) === endDate.slice(0, 4);

  return {
    period: period === 'last_week' ? 'last_week' : 'this_week',
    periodLabel: period === 'last_week' ? 'Last Week' : 'This Week',
    dateRangeLabel: `${formatYMDShort(startDate, !sameYear)} – ${formatYMDShort(endDate, true)}`,
    startDate,
    endDate
  };
}

/**
 * Fallback local pipeline analytics calculator (used when backend is offline).
 */
export function computeLocalPipelineAnalytics(leads = [], period = 'this_week') {
  const bounds = getKolkataPeriodBounds(period);
  const isAllTime = bounds.period === 'all_time';

  let newLeads = 0;
  let wonLeads = 0;
  let lostLeads = 0;

  leads.forEach((lead) => {
    const createdYMD = toKolkataDateString(lead.createdAt || lead.created_at);
    const transitionYMD = toKolkataDateString(
      lead.updatedAt || lead.updated_at || lead.createdAt || lead.created_at
    );

    if (isAllTime) {
      newLeads++;
      if (lead.status === 'Won') wonLeads++;
      if (lead.status === 'Lost') lostLeads++;
    } else {
      if (createdYMD && createdYMD >= bounds.startDate && createdYMD <= bounds.endDate) {
        newLeads++;
      }
      if (transitionYMD && transitionYMD >= bounds.startDate && transitionYMD <= bounds.endDate) {
        if (lead.status === 'Won') wonLeads++;
        if (lead.status === 'Lost') lostLeads++;
      }
    }
  });

  const resolvedLeads = wonLeads + lostLeads;
  const winRate = resolvedLeads > 0 ? Number(((wonLeads / resolvedLeads) * 100).toFixed(1)) : 0;
  const conversionRate = newLeads > 0 ? Number(((wonLeads / newLeads) * 100).toFixed(1)) : 0;

  return {
    period: bounds.period,
    periodLabel: bounds.periodLabel,
    dateRangeLabel: bounds.dateRangeLabel,
    startDate: bounds.startDate,
    endDate: bounds.endDate,
    timezone: KOLKATA_TIMEZONE,
    newLeads,
    wonLeads,
    lostLeads,
    resolvedLeads,
    winRate,
    conversionRate,
    totalLeads: newLeads
  };
}


