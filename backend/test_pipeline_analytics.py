import os
import sys
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import models
from database import Base, get_db
import analytics_service
import migrate_db
from main import app


IST = timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata")


def ist_to_naive_utc(year, month, day, hour=12, minute=0, second=0) -> datetime:
    dt_ist = datetime(year, month, day, hour, minute, second, tzinfo=IST)
    return dt_ist.astimezone(timezone.utc).replace(tzinfo=None)


class TestPipelineAnalytics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool
        )
        cls.TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=cls.engine)

    def setUp(self):
        Base.metadata.create_all(bind=self.engine)
        self.db = self.TestingSessionLocal()

        def override_get_db():
            db = self.TestingSessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(bind=self.engine)
        app.dependency_overrides.clear()

    def _create_lead_with_timestamps(
        self,
        company_name: str,
        status: str,
        created_utc: datetime,
        transitions=None
    ) -> models.Lead:
        lead = models.Lead(
            company_name=company_name,
            contact_person="Test User",
            email="test@example.com",
            phone="1234567890",
            city="Mumbai",
            status=status,
            follow_up_date="2026-12-10",
            deal_value=10000.0,
            notes="",
            created_at=created_utc,
            updated_at=created_utc,
        )
        self.db.add(lead)
        self.db.flush()

        if transitions is None:
            analytics_service.record_status_transition(
                self.db, lead.id, None, status, changed_at=created_utc
            )
        else:
            for from_st, to_st, ts in transitions:
                self.db.add(models.LeadStatusHistory(
                    lead_id=lead.id,
                    from_status=from_st,
                    to_status=to_st,
                    changed_at=ts
                ))
        self.db.commit()
        return lead

    def test_empty_dataset(self):
        """All periods handle empty database cleanly with 0s and no division errors."""
        now_ist = datetime(2026, 12, 4, 15, 0, 0, tzinfo=IST)  # Friday
        for period in ("this_week", "last_week", "all_time"):
            res = analytics_service.compute_pipeline_analytics(self.db, period=period, now_ist=now_ist)
            self.assertEqual(res["new_leads"], 0)
            self.assertEqual(res["won_leads"], 0)
            self.assertEqual(res["lost_leads"], 0)
            self.assertEqual(res["resolved_leads"], 0)
            self.assertEqual(res["win_rate"], 0.0)
            self.assertEqual(res["conversion_rate"], 0.0)
            self.assertEqual(res["total_leads"], 0)

    def test_kolkata_week_boundaries_monday_to_sunday(self):
        """Verify Monday 00:00 IST to Sunday 23:59:59 IST boundaries across weeks."""
        # Reference: Friday, Dec 4, 2026 (This Week: Nov 30 - Dec 6; Last Week: Nov 23 - Nov 29)
        now_ist = datetime(2026, 12, 4, 15, 30, 0, tzinfo=IST)

        # Sunday Nov 29, 23:55 IST (18:25 UTC) -> MUST belong to Last Week
        self._create_lead_with_timestamps(
            "LastWeek Sunday Late",
            "Won",
            ist_to_naive_utc(2026, 11, 29, 23, 55, 0)
        )
        # Monday Nov 30, 00:05 IST (Nov 29 18:35 UTC) -> MUST belong to This Week
        self._create_lead_with_timestamps(
            "ThisWeek Monday Early",
            "Won",
            ist_to_naive_utc(2026, 11, 30, 0, 5, 0)
        )
        # Sunday Dec 6, 23:50 IST -> MUST belong to This Week
        self._create_lead_with_timestamps(
            "ThisWeek Sunday Late",
            "Lost",
            ist_to_naive_utc(2026, 12, 6, 23, 50, 0)
        )
        # Monday Nov 23, 00:05 IST -> MUST belong to Last Week
        self._create_lead_with_timestamps(
            "LastWeek Monday Early",
            "New",
            ist_to_naive_utc(2026, 11, 23, 0, 5, 0)
        )
        # Sunday Nov 22, 23:55 IST -> Two weeks ago (only in All Time)
        self._create_lead_with_timestamps(
            "TwoWeeksAgo Sunday",
            "Lost",
            ist_to_naive_utc(2026, 11, 22, 23, 55, 0)
        )

        this_wk = analytics_service.compute_pipeline_analytics(self.db, "this_week", now_ist=now_ist)
        self.assertEqual(this_wk["start_date"], "2026-11-30")
        self.assertEqual(this_wk["end_date"], "2026-12-06")
        self.assertEqual(this_wk["new_leads"], 2)
        self.assertEqual(this_wk["total_leads"], 2)
        self.assertEqual(this_wk["won_leads"], 1)
        self.assertEqual(this_wk["lost_leads"], 1)
        self.assertEqual(this_wk["win_rate"], 50.0)
        self.assertEqual(this_wk["conversion_rate"], 50.0)

        last_wk = analytics_service.compute_pipeline_analytics(self.db, "last_week", now_ist=now_ist)
        self.assertEqual(last_wk["start_date"], "2026-11-23")
        self.assertEqual(last_wk["end_date"], "2026-11-29")
        self.assertEqual(last_wk["new_leads"], 2)
        self.assertEqual(last_wk["total_leads"], 2)
        self.assertEqual(last_wk["won_leads"], 1)
        self.assertEqual(last_wk["lost_leads"], 0)
        self.assertEqual(last_wk["win_rate"], 100.0)
        self.assertEqual(last_wk["conversion_rate"], 50.0)

        all_time = analytics_service.compute_pipeline_analytics(self.db, "all_time", now_ist=now_ist)
        self.assertEqual(all_time["new_leads"], 5)
        self.assertEqual(all_time["total_leads"], 5)
        self.assertEqual(all_time["won_leads"], 2)
        self.assertEqual(all_time["lost_leads"], 2)
        self.assertEqual(all_time["win_rate"], 50.0)
        self.assertEqual(all_time["conversion_rate"], 40.0)

    def test_status_transition_date_vs_creation_date(self):
        """
        Won/Lost counts must use status transition dates, NOT lead creation dates.
        """
        now_ist = datetime(2026, 12, 4, 15, 0, 0, tzinfo=IST)

        # Created 2 weeks ago (Nov 20), won Last Week (Nov 25)
        self._create_lead_with_timestamps(
            "Older Created Won Last Week",
            "Won",
            ist_to_naive_utc(2026, 11, 20, 10, 0, 0),
            transitions=[
                (None, "New", ist_to_naive_utc(2026, 11, 20, 10, 0, 0)),
                ("New", "Won", ist_to_naive_utc(2026, 11, 25, 14, 0, 0)),
            ]
        )

        # Created Last Week (Nov 24), won This Week (Dec 2)
        self._create_lead_with_timestamps(
            "Last Week Created Won This Week",
            "Won",
            ist_to_naive_utc(2026, 11, 24, 11, 0, 0),
            transitions=[
                (None, "New", ist_to_naive_utc(2026, 11, 24, 11, 0, 0)),
                ("New", "Meeting", ist_to_naive_utc(2026, 11, 26, 16, 0, 0)),
                ("Meeting", "Won", ist_to_naive_utc(2026, 12, 2, 12, 0, 0)),
            ]
        )

        # Created Last Week (Nov 25), lost This Week (Dec 3)
        self._create_lead_with_timestamps(
            "Last Week Created Lost This Week",
            "Lost",
            ist_to_naive_utc(2026, 11, 25, 9, 0, 0),
            transitions=[
                (None, "New", ist_to_naive_utc(2026, 11, 25, 9, 0, 0)),
                ("New", "Lost", ist_to_naive_utc(2026, 12, 3, 17, 0, 0)),
            ]
        )

        # Last Week: 2 created, 1 won (from older lead!), 0 lost
        last_wk = analytics_service.compute_pipeline_analytics(self.db, "last_week", now_ist=now_ist)
        self.assertEqual(last_wk["new_leads"], 2)
        self.assertEqual(last_wk["won_leads"], 1)
        self.assertEqual(last_wk["lost_leads"], 0)
        self.assertEqual(last_wk["win_rate"], 100.0)
        self.assertEqual(last_wk["conversion_rate"], 50.0)

        # This Week: 0 created, 1 won, 1 lost -> win_rate=50%, conversion_rate=0% (0 new leads)
        this_wk = analytics_service.compute_pipeline_analytics(self.db, "this_week", now_ist=now_ist)
        self.assertEqual(this_wk["new_leads"], 0)
        self.assertEqual(this_wk["total_leads"], 0)
        self.assertEqual(this_wk["won_leads"], 1)
        self.assertEqual(this_wk["lost_leads"], 1)
        self.assertEqual(this_wk["win_rate"], 50.0)
        self.assertEqual(this_wk["conversion_rate"], 0.0)

        # All Time: 3 created, 2 won, 1 lost -> win_rate=66.7%, conversion_rate=66.7%
        all_time = analytics_service.compute_pipeline_analytics(self.db, "all_time", now_ist=now_ist)
        self.assertEqual(all_time["new_leads"], 3)
        self.assertEqual(all_time["won_leads"], 2)
        self.assertEqual(all_time["lost_leads"], 1)
        self.assertEqual(all_time["win_rate"], 66.7)
        self.assertEqual(all_time["conversion_rate"], 66.7)

    def test_no_duplicate_counting_and_status_reversal(self):
        """Multiple transitions of the same lead in one week should never duplicate counts."""
        now_ist = datetime(2026, 12, 4, 15, 0, 0, tzinfo=IST)

        # Toggled New -> Won -> Meeting -> Won in the same week -> counts as 1 Won
        self._create_lead_with_timestamps(
            "Toggled Won Lead",
            "Won",
            ist_to_naive_utc(2026, 12, 1, 10, 0, 0),
            transitions=[
                (None, "New", ist_to_naive_utc(2026, 12, 1, 10, 0, 0)),
                ("New", "Won", ist_to_naive_utc(2026, 12, 1, 11, 0, 0)),
                ("Won", "Meeting", ist_to_naive_utc(2026, 12, 2, 10, 0, 0)),
                ("Meeting", "Won", ist_to_naive_utc(2026, 12, 3, 12, 0, 0)),
            ]
        )

        # Toggled New -> Won -> Lost in the same week -> counts as 0 Won, 1 Lost
        self._create_lead_with_timestamps(
            "Corrected To Lost Lead",
            "Lost",
            ist_to_naive_utc(2026, 12, 1, 14, 0, 0),
            transitions=[
                (None, "New", ist_to_naive_utc(2026, 12, 1, 14, 0, 0)),
                ("New", "Won", ist_to_naive_utc(2026, 12, 1, 15, 0, 0)),
                ("Won", "Lost", ist_to_naive_utc(2026, 12, 2, 16, 0, 0)),
            ]
        )

        this_wk = analytics_service.compute_pipeline_analytics(self.db, "this_week", now_ist=now_ist)
        self.assertEqual(this_wk["new_leads"], 2)
        self.assertEqual(this_wk["won_leads"], 1)
        self.assertEqual(this_wk["lost_leads"], 1)
        self.assertEqual(this_wk["resolved_leads"], 2)
        self.assertEqual(this_wk["win_rate"], 50.0)

    def test_api_endpoints_and_transition_recording(self):
        """Test GET /api/analytics/pipeline and automatic transition recording on CRUD."""
        # Empty initially
        res = self.client.get("/api/analytics/pipeline")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["period"], "this_week")
        self.assertEqual(data["newLeads"], 0)
        self.assertEqual(data["winRate"], 0.0)

        # Invalid period -> 400
        res_bad = self.client.get("/api/analytics/pipeline?period=invalid")
        self.assertEqual(res_bad.status_code, 400)

        # Create 2 leads via API (created in This Week)
        r1 = self.client.post("/api/leads", json={
            "companyName": "Alpha Co",
            "followUpDate": "2026-12-08",
            "status": "New",
            "dealValue": 10000
        })
        self.assertEqual(r1.status_code, 201)
        id1 = r1.json()["id"]

        r2 = self.client.post("/api/leads", json={
            "companyName": "Beta Co",
            "followUpDate": "2026-12-08",
            "status": "Contacted",
            "dealValue": 20000
        })
        self.assertEqual(r2.status_code, 201)
        id2 = r2.json()["id"]

        # Transition id1 -> Won, and edit notes without changing status
        self.client.put(f"/api/leads/{id1}", json={"status": "Won"})
        self.client.put(f"/api/leads/{id1}", json={"status": "Won", "notes": "Closed deal"})

        # Verify only 2 history rows exist for id1 (None->New, New->Won)
        hist_count = self.db.query(models.LeadStatusHistory).filter(
            models.LeadStatusHistory.lead_id == id1
        ).count()
        self.assertEqual(hist_count, 2)

        # Transition id2 -> Lost
        self.client.put(f"/api/leads/{id2}", json={"status": "Lost"})

        res2 = self.client.get("/api/analytics/pipeline?period=this_week")
        self.assertEqual(res2.status_code, 200)
        d2 = res2.json()
        self.assertEqual(d2["newLeads"], 2)
        self.assertEqual(d2["wonLeads"], 1)
        self.assertEqual(d2["lostLeads"], 1)
        self.assertEqual(d2["winRate"], 50.0)
        self.assertEqual(d2["conversionRate"], 50.0)
        self.assertEqual(d2["totalLeads"], 2)

        # Delete id2 -> counts update immediately without orphaned history
        del_res = self.client.delete(f"/api/leads/{id2}")
        self.assertEqual(del_res.status_code, 200)

        res3 = self.client.get("/api/analytics/pipeline?period=this_week")
        d3 = res3.json()
        self.assertEqual(d3["newLeads"], 1)
        self.assertEqual(d3["wonLeads"], 1)
        self.assertEqual(d3["lostLeads"], 0)
        self.assertEqual(d3["winRate"], 100.0)

    def test_migration_backfills_legacy_sqlite_db(self):
        """Legacy SQLite DB without lead_status_history is migrated with 100% data preservation."""
        fd, temp_db = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            conn = sqlite3.connect(temp_db)
            conn.execute("""
                CREATE TABLE leads (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    company_name VARCHAR(255) NOT NULL,
                    contact_person VARCHAR(255) DEFAULT '',
                    email VARCHAR(255) DEFAULT '',
                    phone VARCHAR(50) DEFAULT '',
                    city VARCHAR(100) NOT NULL DEFAULT 'Unknown',
                    status VARCHAR(50) NOT NULL DEFAULT 'New',
                    follow_up_date VARCHAR(50) NOT NULL,
                    deal_value FLOAT NOT NULL DEFAULT 0.0,
                    notes TEXT DEFAULT '',
                    created_at DATETIME,
                    updated_at DATETIME
                )
            """)
            conn.execute("""
                INSERT INTO leads (company_name, status, follow_up_date, created_at, updated_at)
                VALUES ('Legacy Won Co', 'Won', '2026-12-01', '2026-11-20 10:00:00', '2026-11-25 12:00:00')
            """)
            conn.execute("""
                INSERT INTO leads (company_name, status, follow_up_date, created_at, updated_at)
                VALUES ('Legacy New Co', 'New', '2026-12-01', '2026-11-24 10:00:00', '2026-11-24 10:00:00')
            """)
            conn.commit()
            conn.close()

            ok = migrate_db.run_migration(temp_db)
            self.assertTrue(ok)

            # Running a second time is idempotent
            ok2 = migrate_db.run_migration(temp_db)
            self.assertTrue(ok2)

            conn = sqlite3.connect(temp_db)
            rows = conn.execute("SELECT lead_id, to_status, changed_at FROM lead_status_history ORDER BY lead_id").fetchall()
            conn.close()
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0][1], "Won")
            self.assertEqual(rows[0][2], "2026-11-25 12:00:00")
            self.assertEqual(rows[1][1], "New")
            self.assertEqual(rows[1][2], "2026-11-24 10:00:00")
        finally:
            if os.path.exists(temp_db):
                os.remove(temp_db)


if __name__ == "__main__":
    unittest.main()
