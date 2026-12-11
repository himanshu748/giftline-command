#!/usr/bin/env python3
"""Offline verification for Giftline Command's deterministic decision logic."""

from pathlib import Path
import json
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "service"))
sys.path.insert(0, str(ROOT))

from control_tower import demand_shortages  # noqa: E402
from humidity_alert import evaluate_archive  # noqa: E402
from supplier_scoring import score_supplier_facts  # noqa: E402
from fetch_dataset import fetch_dataset  # noqa: E402


class SupplierScoringTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = score_supplier_facts(fetch_dataset(ROOT / "dataset", quiet=True))

    def test_cohort_size(self):
        self.assertEqual(len(self.facts), 1510)

    def test_requested_delivery_baseline(self):
        self.assertEqual(sum(int(row["requestedDue"]) for row in self.facts), 1267)
        self.assertEqual(sum(int(row["requestedOnTime"]) for row in self.facts), 1006)

    def test_committed_delivery_baseline(self):
        self.assertEqual(sum(int(row["committedDue"]) for row in self.facts), 1277)
        self.assertEqual(sum(int(row["committedOnTime"]) for row in self.facts), 672)

    def test_fact_contract(self):
        for row in self.facts:
            self.assertLessEqual(row["requestedOnTime"], row["requestedDue"])
            self.assertLessEqual(row["committedOnTime"], row["committedDue"])
            self.assertIn(row["requestedBucket"], {"onTime", "late", "incomplete", "future", "unknown"})
            self.assertIn(row["committedBucket"], {"onTime", "late", "incomplete", "future", "unknown"})


class DemandShortageTest(unittest.TestCase):
    def test_order_revenue_and_exposure_count_each_order_once(self):
        open_sales = [
            {"orderid": "O1", "productid": "BASKET", "quantity": 2, "ordervalue": 100},
            {"orderid": "O1", "productid": "BASKET", "quantity": 1, "ordervalue": 100},
        ]
        bom = [{"productid": "BASKET", "itemid": "CANDY", "quantity": 1, "isalternate": 0}]
        inventory = [{"productid": "CANDY", "quantity": 1, "expirationdate": "2027-02-01 00:00:00"}]
        result = demand_shortages(open_sales, bom, inventory, {"CANDY": {"name": "Candy"}})
        self.assertEqual(result["openOrders"], 1)
        self.assertEqual(result["openRevenue"], 100)
        self.assertEqual(result["shortages"][0]["revenueAtStake"], 100)
        self.assertEqual(result["shortages"][0]["affectedOrders"], 1)


class HumidityTest(unittest.TestCase):
    def test_archived_nws_replay_detects_consecutive_high_hours(self):
        archive = json.loads((ROOT / "service" / "nws-hourly-archive.json").read_text())
        risk = evaluate_archive(archive, "LOC-WARE-001")
        self.assertEqual(risk["state"], "risk")
        self.assertEqual(risk["uid"], "GL-HUM-LOC-WARE-001-20261210T0100Z")
        self.assertGreaterEqual(risk["peakOutdoorRelativeHumidityPct"], 80)
        self.assertEqual(len(risk["hourlyOutdoorRelativeHumidityPct"]), 2)


if __name__ == "__main__":
    unittest.main()
