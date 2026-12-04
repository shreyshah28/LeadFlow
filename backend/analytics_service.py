from datetime import datetime, date, timedelta, timezone
from typing import Optional, Dict, Any, Tuple
from sqlalchemy.orm import Session

import models

KOLKATA_TZ_NAME = "Asia/Kolkata"
KOLKATA_FALLBACK_TZ = timezone(timedelta(hours=5, minutes=30), name=KOLKATA_TZ_NAME)
VALID_PERIODS = ("this_week", "last_week", "all_time")


def get_kolkata_tz():
    """Return ZoneInfo('Asia/Kolkata') with fixed +05:30 fallback."""
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(KOLKATA_TZ_NAME)
    except Exception:
        return KOLKATA_FALLBACK_TZ


def get_now_kolkata() -> datetime:
    """Return current timezone-aware datetime in Asia/Kolkata."""
    return datetime.now(get_kolkata_tz())


def format_date_range_label(start_date: date, end_date: date) -> str:
    """Format Monday-Sunday date range concisely, e.g. 'Nov 30 – Dec 6, 2026'."""
    if start_date.year == end_date.year:
        start_str = start_date.strftime("%b %d").replace(" 0", " ")
        end_str = end_date.strftime("%b %d, %Y").replace(" 0", " ")
        return f"{start_str} – {end_str}"
    start_str = start_date.strftime("%b %d, %Y").replace(" 0", " ")
    end_str = end_date.strftime("%b %d, %Y").replace(" 0", " ")
    return f"{start_str} – {end_str}"


def get_period_bounds_ist(
    period: str = "this_week",
    now_ist: Optional[datetime] = None
) -> Dict[str, Any]:
    """
    Calculate period boundaries in Asia/Kolkata (Monday to Sunday weeks)
    and return naive UTC start/end_exclusive datetimes for DB filtering.
    """
    normalized = (period or "this_week").strip().lower()
    if normalized not in VALID_PERIODS:
        raise ValueError(f"Invalid period '{period}'. Allowed: {', '.join(VALID_PERIODS)}")

    tz = get_kolkata_tz()
    if now_ist is None:
        current_ist = datetime.now(tz)
    elif now_ist.tzinfo is None:
        current_ist = now_ist.replace(tzinfo=tz)
    else:
        current_ist = now_ist.astimezone(tz)

    if normalized == "all_time":
        return {
            "period": "all_time",
            "period_label": "All Time",
            "date_range_label": "All available records",
            "start_date": None,
            "end_date": None,
            "start_utc_naive": None,
            "end_exclusive_utc_naive": None,
        }

    today_ist = current_ist.date()
    this_monday = today_ist - timedelta(days=today_ist.weekday())

    if normalized == "this_week":
        start_d = this_monday
        end_d = this_monday + timedelta(days=6)
        period_label = "This Week"
    else:  # last_week
        start_d = this_monday - timedelta(days=7)
        end_d = this_monday - timedelta(days=1)
        period_label = "Last Week"

    start_ist = datetime(start_d.year, start_d.month, start_d.day, 0, 0, 0, tzinfo=tz)
    end_exclusive_date = end_d + timedelta(days=1)
    end_exclusive_ist = datetime(
        end_exclusive_date.year,
        end_exclusive_date.month,
        end_exclusive_date.day,
        0, 0, 0,
        tzinfo=tz
    )

    start_utc_naive = start_ist.astimezone(timezone.utc).replace(tzinfo=None)
    end_exclusive_utc_naive = end_exclusive_ist.astimezone(timezone.utc).replace(tzinfo=None)

    return {
        "period": normalized,
        "period_label": period_label,
        "date_range_label": format_date_range_label(start_d, end_d),
        "start_date": start_d.strftime("%Y-%m-%d"),
        "end_date": end_d.strftime("%Y-%m-%d"),
        "start_utc_naive": start_utc_naive,
        "end_exclusive_utc_naive": end_exclusive_utc_naive,
    }


def record_status_transition(
    db: Session,
    lead_id: int,
    from_status: Optional[str],
    to_status: str,
    changed_at: Optional[datetime] = None
) -> Optional[models.LeadStatusHistory]:
    """
    Record a lead status transition in lead_status_history only when the status
    actually changes (or on initial creation where from_status is None).
    """
    if from_status is not None and from_status == to_status:
        return None

    ts = changed_at or datetime.utcnow()
    entry = models.LeadStatusHistory(
        lead_id=lead_id,
        from_status=from_status,
        to_status=to_status,
        changed_at=ts
    )
    db.add(entry)
    return entry


def backfill_missing_status_history(db: Session) -> int:
    """
    Idempotently backfill initial status history rows for any existing leads
    that do not yet have entries in lead_status_history.
    """
    existing_ids_subq = db.query(models.LeadStatusHistory.lead_id).distinct()
    leads_without_history = (
        db.query(models.Lead)
        .filter(~models.Lead.id.in_(existing_ids_subq))
        .all()
    )
    if not leads_without_history:
        return 0

    now = datetime.utcnow()
    for lead in leads_without_history:
        if lead.status in ("Won", "Lost"):
            ts = lead.updated_at or lead.created_at or now
        else:
            ts = lead.created_at or lead.updated_at or now
        db.add(models.LeadStatusHistory(
            lead_id=lead.id,
            from_status=None,
            to_status=lead.status,
            changed_at=ts
        ))
    db.commit()
    return len(leads_without_history)


def _to_naive_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def compute_pipeline_analytics(
    db: Session,
    period: str = "this_week",
    now_ist: Optional[datetime] = None
) -> Dict[str, Any]:
    """
    Compute period-based pipeline analytics using Asia/Kolkata week boundaries:
    - New Leads / Total Leads: leads created during the selected period (created_at)
    - Won Leads / Lost Leads: distinct leads whose latest transition in the
      selected period converted them to Won or Lost (lead_status_history.changed_at)
    - Win Rate: won_leads / (won_leads + lost_leads) * 100
    - Conversion Rate: won_leads / new_leads * 100
    """
    bounds = get_period_bounds_ist(period, now_ist=now_ist)
    norm_period = bounds["period"]
    start_utc = bounds["start_utc_naive"]
    end_excl_utc = bounds["end_exclusive_utc_naive"]

    if norm_period == "all_time":
        created_count = db.query(models.Lead).count()
        # For All Time, look at each lead's latest status transition (or current status fallback)
        all_leads = db.query(models.Lead.id, models.Lead.status).all()
        won_leads = sum(1 for _, st in all_leads if st == "Won")
        lost_leads = sum(1 for _, st in all_leads if st == "Lost")
    else:
        created_count = (
            db.query(models.Lead)
            .filter(
                models.Lead.created_at.isnot(None),
                models.Lead.created_at >= start_utc,
                models.Lead.created_at < end_excl_utc
            )
            .count()
        )

        # Query transitions within the selected window, newest first, joined with Lead
        # so deleted leads are never counted and each lead is evaluated once per period.
        window_transitions = (
            db.query(models.LeadStatusHistory.lead_id, models.LeadStatusHistory.to_status)
            .join(models.Lead, models.Lead.id == models.LeadStatusHistory.lead_id)
            .filter(
                models.LeadStatusHistory.changed_at >= start_utc,
                models.LeadStatusHistory.changed_at < end_excl_utc
            )
            .order_by(models.LeadStatusHistory.changed_at.desc(), models.LeadStatusHistory.id.desc())
            .all()
        )

        latest_status_in_period: Dict[int, str] = {}
        for lead_id, to_status in window_transitions:
            if lead_id not in latest_status_in_period:
                latest_status_in_period[lead_id] = to_status

        # Defensive fallback for any lead without history rows (e.g. direct raw inserts)
        existing_hist_ids = db.query(models.LeadStatusHistory.lead_id).distinct()
        unhistoried_leads = (
            db.query(models.Lead)
            .filter(
                models.Lead.status.in_(["Won", "Lost"]),
                ~models.Lead.id.in_(existing_hist_ids)
            )
            .all()
        )
        for lead in unhistoried_leads:
            ts = _to_naive_utc(lead.updated_at or lead.created_at)
            if ts is not None and start_utc <= ts < end_excl_utc:
                latest_status_in_period.setdefault(lead.id, lead.status)

        won_leads = sum(1 for st in latest_status_in_period.values() if st == "Won")
        lost_leads = sum(1 for st in latest_status_in_period.values() if st == "Lost")

    new_leads = created_count
    total_leads = created_count
    resolved_leads = won_leads + lost_leads

    win_rate = round((won_leads / resolved_leads) * 100, 1) if resolved_leads > 0 else 0.0
    conversion_rate = round((won_leads / new_leads) * 100, 1) if new_leads > 0 else 0.0

    return {
        "period": norm_period,
        "period_label": bounds["period_label"],
        "date_range_label": bounds["date_range_label"],
        "start_date": bounds["start_date"],
        "end_date": bounds["end_date"],
        "timezone": KOLKATA_TZ_NAME,
        "new_leads": new_leads,
        "won_leads": won_leads,
        "lost_leads": lost_leads,
        "resolved_leads": resolved_leads,
        "win_rate": win_rate,
        "conversion_rate": conversion_rate,
        "total_leads": total_leads,
    }
