import React from 'react';
import {
  TrendingUp,
  UserPlus,
  Trophy,
  XCircle,
  Percent,
  Users,
  CalendarRange,
  Sparkles
} from 'lucide-react';

const PERIOD_OPTIONS = [
  { id: 'this_week', label: 'This Week' },
  { id: 'last_week', label: 'Last Week' },
  { id: 'all_time', label: 'All Time' }
];

function formatPercent(val) {
  const num = Number(val) || 0;
  return Number.isInteger(num) ? String(num) : num.toFixed(1);
}

export default function PipelineWinRate({
  analytics,
  selectedPeriod = 'this_week',
  onSelectPeriod,
  isLoading = false
}) {
  const data = analytics || {
    period: selectedPeriod,
    periodLabel:
      selectedPeriod === 'last_week'
        ? 'Last Week'
        : selectedPeriod === 'all_time'
        ? 'All Time'
        : 'This Week',
    dateRangeLabel: selectedPeriod === 'all_time' ? 'All available records' : 'Current week',
    newLeads: 0,
    wonLeads: 0,
    lostLeads: 0,
    resolvedLeads: 0,
    winRate: 0,
    conversionRate: 0,
    totalLeads: 0
  };

  const newLeads = data.newLeads ?? data.new_leads ?? 0;
  const wonLeads = data.wonLeads ?? data.won_leads ?? 0;
  const lostLeads = data.lostLeads ?? data.lost_leads ?? 0;
  const resolvedLeads = data.resolvedLeads ?? data.resolved_leads ?? wonLeads + lostLeads;
  const winRate = data.winRate ?? data.win_rate ?? 0;
  const conversionRate = data.conversionRate ?? data.conversion_rate ?? 0;
  const totalLeads = data.totalLeads ?? data.total_leads ?? newLeads;
  const periodLabel = data.periodLabel ?? data.period_label ?? 'This Week';
  const dateRangeLabel = data.dateRangeLabel ?? data.date_range_label ?? '';

  const isEmpty = newLeads === 0 && wonLeads === 0 && lostLeads === 0;
  const wonPercent = Math.min(100, Math.max(0, Number(winRate) || 0));
  const lostPercent = resolvedLeads > 0 ? Math.max(0, 100 - wonPercent) : 0;

  const metrics = [
    {
      id: 'new_leads',
      label: 'New Leads',
      value: newLeads,
      subtext: 'Created in period',
      icon: UserPlus,
      toneClass: 'metric-sky'
    },
    {
      id: 'won_leads',
      label: 'Won Leads',
      value: wonLeads,
      subtext: 'Converted to Won',
      icon: Trophy,
      toneClass: 'metric-emerald'
    },
    {
      id: 'lost_leads',
      label: 'Lost Leads',
      value: lostLeads,
      subtext: 'Converted to Lost',
      icon: XCircle,
      toneClass: 'metric-rose'
    },
    {
      id: 'win_rate',
      label: 'Win Rate',
      value: `${formatPercent(winRate)}%`,
      subtext: resolvedLeads > 0 ? `${wonLeads} of ${resolvedLeads} resolved` : 'No resolved deals',
      icon: TrendingUp,
      toneClass: 'metric-emerald-strong'
    },
    {
      id: 'conversion_rate',
      label: 'Conversion Rate',
      value: `${formatPercent(conversionRate)}%`,
      subtext: newLeads > 0 ? `Won vs ${newLeads} new leads` : 'No new leads in period',
      icon: Percent,
      toneClass: 'metric-teal'
    },
    {
      id: 'total_leads',
      label: 'Total Leads',
      value: totalLeads,
      subtext: 'Created in period',
      icon: Users,
      toneClass: 'metric-slate'
    }
  ];

  return (
    <section
      className={`pipeline-analytics-panel card ${isLoading ? 'is-refreshing' : ''}`}
      aria-label="Pipeline Win Rate"
    >
      <div className="panel-header pipeline-panel-header">
        <div className="panel-title-group">
          <div className="panel-icon-badge pipeline-icon-badge">
            <TrendingUp size={18} />
          </div>
          <div>
            <h2 className="panel-title">Pipeline Win Rate</h2>
            <p className="panel-subtitle pipeline-period-subtitle">
              <CalendarRange size={13} className="inline-calendar-icon" />
              <span className="pipeline-period-name">{periodLabel}</span>
              <span aria-hidden="true">•</span>
              <span>{dateRangeLabel}</span>
              {selectedPeriod !== 'all_time' && <span className="tz-tag">IST</span>}
            </p>
          </div>
        </div>

        {/* Time Period Filter Pills */}
        <div
          className="panel-tab-pills pipeline-period-tabs"
          role="tablist"
          aria-label="Pipeline Win Rate Period Filter"
        >
          {PERIOD_OPTIONS.map((option) => {
            const isActive = selectedPeriod === option.id;
            return (
              <button
                key={option.id}
                type="button"
                role="tab"
                aria-selected={isActive}
                className={`pill-btn ${isActive ? 'pill-active' : ''}`}
                onClick={() => onSelectPeriod(option.id)}
              >
                {option.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Win Rate Visual Progress Bar */}
      <div className="pipeline-progress-banner">
        <div className="pipeline-progress-top">
          <div className="pipeline-progress-summary">
            <span className="pipeline-headline-label">Resolved Win Rate</span>
            <span className="pipeline-headline-ratio">
              {resolvedLeads > 0
                ? `${wonLeads} Won • ${lostLeads} Lost (${resolvedLeads} resolved)`
                : 'No Won or Lost transitions recorded in this period'}
            </span>
          </div>
          <span className="pipeline-headline-value">{formatPercent(winRate)}%</span>
        </div>

        <div
          className="pipeline-progress-track"
          role="progressbar"
          aria-valuenow={wonPercent}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-label={`Win Rate ${formatPercent(winRate)}%`}
        >
          {resolvedLeads > 0 ? (
            <>
              <div
                className="pipeline-progress-won"
                style={{ width: `${wonPercent}%` }}
                title={`Won: ${wonLeads} (${formatPercent(winRate)}%)`}
              />
              {lostPercent > 0 && (
                <div
                  className="pipeline-progress-lost"
                  style={{ width: `${lostPercent}%` }}
                  title={`Lost: ${lostLeads} (${formatPercent(lostPercent)}%)`}
                />
              )}
            </>
          ) : (
            <div className="pipeline-progress-empty" />
          )}
        </div>
      </div>

      {/* Meaningful Empty State Banner */}
      {isEmpty && (
        <div className="pipeline-empty-state" role="status">
          <div className="pipeline-empty-info">
            <div className="pipeline-empty-icon">
              <Sparkles size={18} />
            </div>
            <div>
              <p className="pipeline-empty-title">No pipeline activity for {periodLabel}</p>
              <p className="pipeline-empty-desc">
                No leads were created or moved to Won/Lost during {dateRangeLabel}.
              </p>
            </div>
          </div>
          <div className="pipeline-empty-actions">
            {selectedPeriod !== 'last_week' && (
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => onSelectPeriod('last_week')}
              >
                View Last Week
              </button>
            )}
            {selectedPeriod !== 'all_time' && (
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => onSelectPeriod('all_time')}
              >
                View All Time
              </button>
            )}
          </div>
        </div>
      )}

      {/* 6 Period-Based Analytics Metrics */}
      <div className="pipeline-metrics-grid">
        {metrics.map((metric) => {
          const Icon = metric.icon;
          return (
            <div key={metric.id} className={`pipeline-metric-card ${metric.toneClass}`}>
              <div className="pipeline-metric-top">
                <span className="pipeline-metric-label">{metric.label}</span>
                <div className="pipeline-metric-icon">
                  <Icon size={15} />
                </div>
              </div>
              <div className="pipeline-metric-value">{metric.value}</div>
              <div className="pipeline-metric-subtext">{metric.subtext}</div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
