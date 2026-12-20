"""Offline regression for the Embedded Python persistence boundary."""

import json
from pathlib import Path
import sys
import textwrap
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]


class SwapRestReadOnlyTest(unittest.TestCase):
    def run_embedded(self, persist):
        source = (ROOT / "iris/Giftline/SwapDesk.cls").read_text()
        method = source.split("[ Language = python ]\n{\n", 1)[1].split("\n}", 1)[0]
        namespace = {}
        exec("def run(asOf, persist):\n" + textwrap.indent(textwrap.dedent(method), "    "), namespace)
        writes = {}
        sql = Mock(side_effect=lambda statement, *args: [(1,)] if statement.startswith("SELECT COUNT(*)") else [])
        iris = SimpleNamespace(sql=SimpleNamespace(exec=sql), gref=Mock(return_value=writes))
        card = {
            "product": "PROD001", "productName": "Basket",
            "swaps": [{"withName": "A", "replaceName": "B", "unitsPerBasket": 1, "storeNote": "note"}],
            "lots": [{"lotId": "L1", "expiresAt": "2027-01-20"}],
            "lines": 1, "baskets": 1, "revenue": 10, "cliffUnitsUsed": 1,
            "firstShip": "2026-12-11", "signOff": "buyer", "labelChange": False,
        }
        result = {"summary": {}, "comparison": {"saved": 10}, "cards": [card],
                  "rules": {}, "supplierSlipDays": {}}
        planner = SimpleNamespace(compare=Mock(return_value=result))
        with patch.dict(sys.modules, {"iris": iris, "giftline_swap_desk": planner}):
            output = json.loads(namespace["run"]("2026-12-11", persist))
        return output, [call.args[0] for call in sql.call_args_list], writes, iris.gref

    def test_rest_calculation_never_persists(self):
        output, statements, writes, gref = self.run_embedded(False)
        self.assertEqual(output["comparison"], {"saved": 10})
        self.assertTrue(all(statement.startswith("SELECT ") for statement in statements))
        self.assertFalse(any("Giftline.SwapProposal" in statement for statement in statements))
        self.assertEqual(writes, {})
        gref.assert_not_called()

    def test_installer_still_persists_same_comparison(self):
        output, statements, writes, _ = self.run_embedded(True)
        self.assertEqual(output["comparison"], {"saved": 10})
        self.assertIn("DELETE FROM Giftline.SwapProposal", statements)
        self.assertTrue(any(statement.startswith("INSERT INTO Giftline.SwapProposal") for statement in statements))
        self.assertEqual(json.loads(writes["swapDesk"])["comparison"], output["comparison"])

    def test_rest_dispatch_explicitly_disables_persistence(self):
        rest = (ROOT / "iris/Giftline/REST.cls").read_text()
        body = rest.split("ClassMethod SwapDesk() As %Status", 1)[1].split("/// Read back", 1)[0]
        self.assertIn("##class(Giftline.SwapDesk).Run(asOf,0)", body)
        cls = (ROOT / "iris/Giftline/SwapDesk.cls").read_text()
        self.assertIn("persist As %Boolean = 1", cls)


if __name__ == "__main__":
    unittest.main()
