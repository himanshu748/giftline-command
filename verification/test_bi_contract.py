#!/usr/bin/env python3
"""Contract tests for the Power BI PBIP project and live/offline BI schemas."""

from __future__ import annotations

import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
PBIP_DIR = ROOT / "bi" / "powerbi"
MODEL_DIR = PBIP_DIR / "GiftlineCommand.SemanticModel" / "definition"
REPORT_DIR = PBIP_DIR / "GiftlineCommand.Report"

EXPECTED_TABLES = {
    "Suppliers": {
        "supplierId", "supplierName", "totalOrders", "requestedDue", "requestedOnTime",
        "requestedOnTimePct", "committedDue", "committedOnTime", "committedOnTimePct",
        "lateOrders", "incompleteOrders", "openRiskValue", "totalOrderValue", "avgDaysLate",
    },
    "PurchaseOrders": {
        "purchaseOrderId", "supplierId", "supplierName", "snapshotDate",
        "requestedDue", "requestedOnTime", "committedDue", "committedOnTime",
        "requestedBucket", "committedBucket", "orderValue", "openRiskValue", "daysLate", "completedDate",
    },
    "SwapProposals": {
        "snapshotDate", "product", "productName", "swapText", "lines",
        "baskets", "revenue", "cliffUnitsUsed", "firstShip", "lots",
    },
    "InventoryExpiry": {
        "snapshotDate", "lotId", "locationId", "productId", "productName", "category",
        "quantity", "unit", "expirationDate", "daysToExpiry", "expiryBucket",
    },
    "HumidityReadings": {
        "locationId", "startsAt", "relativeHumidity", "inDampRun", "source",
    },
}


def parse_tmdl_symbols(path: Path) -> tuple[set[str], set[str]]:
    columns: set[str] = set()
    measures: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        m_col = re.match(r"^\tcolumn\s+([^\s]+)", line)
        if m_col:
            columns.add(m_col.group(1).strip("'"))
        m_meas = re.match(r"^\tmeasure\s+(?:'([^']+)'|([^\s=]+))", line)
        if m_meas:
            measures.add(m_meas.group(1) or m_meas.group(2))
    return columns, measures


class PowerBIContractTest(unittest.TestCase):
    def test_pbip_json_structure_and_links(self):
        pbip = json.loads((PBIP_DIR / "GiftlineCommand.pbip").read_text(encoding="utf-8"))
        self.assertEqual(pbip["version"], "1.0")
        report_rel = pbip["artifacts"][0]["report"]["path"]
        report_path = PBIP_DIR / report_rel
        self.assertTrue(report_path.is_dir())

        pbir = json.loads((report_path / "definition.pbir").read_text(encoding="utf-8"))
        model_rel = pbir["datasetReference"]["byPath"]["path"]
        model_path = (report_path / model_rel).resolve()
        self.assertTrue((model_path / "definition.pbism").is_file())
        self.assertTrue((model_path / ".platform").is_file())
        self.assertTrue((report_path / ".platform").is_file())

    def test_tmdl_tables_and_power_query_sources(self):
        model_text = (MODEL_DIR / "model.tmdl").read_text(encoding="utf-8")
        for table_name, expected_cols in EXPECTED_TABLES.items():
            self.assertIn(f"ref table {table_name}", model_text)
            tmdl_path = MODEL_DIR / "tables" / f"{table_name}.tmdl"
            self.assertTrue(tmdl_path.is_file(), f"Missing {tmdl_path}")
            cols, _ = parse_tmdl_symbols(tmdl_path)
            self.assertEqual(cols, expected_cols, f"Column mismatch in {table_name}")
            text = tmdl_path.read_text(encoding="utf-8")
            self.assertIn("Web.Contents(ApiBaseUrl", text)
            self.assertIn("Json.Document(", text)

    def test_humidity_trend_uses_a_measure_per_hour(self):
        report = json.loads((REPORT_DIR / "report.json").read_text(encoding="utf-8"))
        visuals = {}
        for section in report["sections"]:
            for container in section["visualContainers"]:
                config = json.loads(container["config"])
                visuals[config["name"]] = config["singleVisual"]
        chart = visuals["line-humidity-forecast"]
        projections = chart["projections"]
        self.assertEqual(projections["Category"][0]["queryRef"], "HumidityReadings.startsAt")
        # A raw column resolves in the model but leaves Desktop's line chart blank.
        value = projections["Y"][0]["queryRef"]
        fields = {field["Name"]: field for field in chart["prototypeQuery"]["Select"]}
        self.assertIn("Measure", fields[value])
        self.assertEqual(value, "HumidityReadings.Peak Humidity %")
        self.assertEqual(fields[value]["Measure"]["Property"], "Peak Humidity %")

    def test_report_visuals_reference_valid_tmdl_symbols(self):
        symbols: dict[str, set[str]] = {}
        for table_name in EXPECTED_TABLES:
            cols, measures = parse_tmdl_symbols(MODEL_DIR / "tables" / f"{table_name}.tmdl")
            symbols[table_name] = cols | measures

        report = json.loads((REPORT_DIR / "report.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(report["sections"]), 3)
        visual_count = 0
        for section in report["sections"]:
            for vc in section["visualContainers"]:
                cfg = json.loads(vc["config"])
                visual_count += 1
                projections = cfg["singleVisual"]["projections"]
                for bucket in projections.values():
                    for item in bucket:
                        qref = item["queryRef"]
                        table_name, prop = qref.split(".", 1)
                        self.assertIn(table_name, symbols, f"Unknown table in queryRef: {qref}")
                        self.assertIn(prop, symbols[table_name], f"Unknown column/measure in queryRef: {qref}")
        self.assertGreaterEqual(visual_count, 12)


if __name__ == "__main__":
    unittest.main()
