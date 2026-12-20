#!/usr/bin/env python3
"""Offline checks for Swap Desk on the official Dec 11 snapshot."""

import datetime as dt
import unittest

from csv_snapshot import snapshot
import control_tower
import swap_desk

AS_OF = dt.date(2026, 12, 11)


class SwapDeskTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = snapshot()
        cls.products = control_tower.product_index(cls.data["products"])
        cls.inputs = control_tower.swap_inputs(cls.data, cls.products)
        cls.result = swap_desk.compare(**cls.inputs)

    def test_store_orders_are_protected_first(self):
        summary = self.result["summary"]
        self.assertEqual(summary["storeOrderLines"], 812)
        self.assertEqual(summary["storeOrderLinesPackable"], 812)

    def test_swaps_help_the_whole_plan(self):
        cmp = self.result["comparison"]
        self.assertGreater(cmp["netRevenueProtected"], 0)
        self.assertLess(cmp["revenueUnpackedWithSwaps"], cmp["revenueUnpackedWithoutSwaps"])
        self.assertLess(cmp["agedOutUnitsWithSwaps"], cmp["agedOutUnitsWithoutSwaps"])
        # Regression baseline for the official snapshot.
        self.assertAlmostEqual(cmp["netRevenueProtected"], 90845.07, places=2)

    def test_swaps_only_use_declared_alternates(self):
        allowed = {(row["productid"], row["substitutefor"], row["itemid"]) for row in self.inputs["bom"] if row["isalternate"] == "1"}
        self.assertTrue(self.result["cards"])
        for card in self.result["cards"]:
            for swap in card["swaps"]:
                self.assertIn((card["product"], swap["replace"], swap["with"]), allowed)

    def test_swapped_lots_stay_sellable_past_ship_date(self):
        for card in self.result["cards"]:
            first_ship = dt.date.fromisoformat(card["firstShip"])
            for lot in card["lots"]:
                self.assertGreater(dt.date.fromisoformat(lot["expiresAt"]), first_ship + dt.timedelta(days=21))

    def test_without_alternates_nothing_is_swapped(self):
        inputs = dict(self.inputs, bom=[row for row in self.inputs["bom"] if row["isalternate"] != "1"])
        plain = swap_desk.swap_plan(**inputs)
        self.assertEqual(plain["summary"]["rescuedLines"], 0)

    def test_every_alternate_has_a_guardrail(self):
        alternates = {row["uid"] for row in self.inputs["bom"] if row["isalternate"] == "1"}
        rails = {row["recipeid"] for row in self.inputs["guardrails"]}
        self.assertEqual(alternates, rails)

    def test_cards_carry_guardrails(self):
        summary = self.result["summary"]
        self.assertEqual(summary["guardrailRows"], 10)
        for card in self.result["cards"]:
            self.assertIn(card["signOff"], {"auto", "buyer"})
            for swap in card["swaps"]:
                self.assertTrue(swap["storeNote"])
                self.assertNotIn("No guardrail", swap["storeNote"])
            self.assertEqual(card["signOff"] == "buyer", any(s["signOff"] == "buyer" for s in card["swaps"]))
        self.assertEqual(summary["buyerSignOffCards"], sum(1 for c in self.result["cards"] if c["signOff"] == "buyer"))

    def test_missing_guardrail_needs_buyer(self):
        plain = swap_desk.swap_plan(**dict(self.inputs, guardrails=[]))
        self.assertTrue(plain["cards"])
        self.assertTrue(all(card["signOff"] == "buyer" for card in plain["cards"]))

    def test_fefo_respects_window(self):
        pool = swap_desk.Pool([
            swap_desk.Lot("old", "X", 5, AS_OF + dt.timedelta(days=21), dt.date.min),
            swap_desk.Lot("ok", "X", 5, AS_OF + dt.timedelta(days=22), dt.date.min),
        ])
        picks = pool.plan(3, AS_OF, 21, 1)
        self.assertEqual([lot.lot_id for lot, _ in picks], ["ok"])

    def test_promise_confidence_is_reproducible(self):
        first = swap_desk.promise_confidence(**self.inputs, runs=3)
        second = swap_desk.promise_confidence(**self.inputs, runs=3)
        self.assertEqual(first["summary"], second["summary"])
        self.assertGreaterEqual(first["summary"]["expectedRevenueAtRiskBefore"], first["summary"]["expectedRevenueAtRiskAfter"])


class ReportTest(unittest.TestCase):
    def test_full_report_builds_from_snapshot(self):
        data = snapshot()
        original = control_tower.fetch_data
        control_tower.fetch_data = lambda: data
        try:
            report = control_tower.build_report()
        finally:
            control_tower.fetch_data = original
        self.assertIn("swapDesk", report)
        self.assertEqual(report["actions"][0]["type"], "SWAP")
        desk = report["swapDesk"]
        scenarios = desk["approvalScenarios"]
        self.assertEqual(len(scenarios), 10)
        self.assertEqual(scenarios[0]["id"], "SWAP-006")
        self.assertEqual(scenarios[0]["forecastShort"], 3902)
        self.assertEqual(scenarios[0]["storeLinesReady"], 812)
        self.assertAlmostEqual(scenarios[0]["unpackedValue"] - desk["summary"]["stillBlockedRevenue"], 56136.05)
        # Withholding a rule can also free scarce stock for more valuable orders.
        self.assertLess(scenarios[-1]["unpackedValue"], desk["summary"]["stillBlockedRevenue"])


if __name__ == "__main__":
    unittest.main()
