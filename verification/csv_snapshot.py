"""Build the same rows the control tower reads from SCO, straight from the contest CSVs.

The offline tests use this so the decision logic is checked without a running IRIS
instance. Column names are lower-case, exactly as the Atelier SQL endpoint returns them.
"""

from __future__ import annotations

import csv
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "service"))
sys.path.insert(0, str(ROOT))

from fetch_dataset import fetch_dataset  # noqa: E402
from supplier_scoring import score_supplier_facts  # noqa: E402


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def snapshot() -> dict[str, list[dict[str, object]]]:
    dataset = fetch_dataset(ROOT / "dataset", quiet=True)
    read = lambda name: _rows(dataset / f"{name}.csv")  # noqa: E731
    bom_rows = read("BOM") + _rows(ROOT / "data" / "basket-substitutions.csv")
    bom = [{"uid": r["bomid"], "productid": r["ProductId"], "itemid": r["ItemId"], "quantity": r["Quantity"],
            "isalternate": "1" if r["Is Alternate"].upper() == "YES" else "0", "substitutefor": r["SubstituteFor"]} for r in bom_rows]
    sales_orders = {r["ID"]: r for r in read("salesOrders")}
    purchase_orders = {r["ID"]: r for r in read("purchaseOrders")}
    open_sales = []
    for line in read("salesOrderLines"):
        order = sales_orders.get(line["OrderId"])
        if order and order["Status"] == "Open":
            open_sales.append({"orderid": order["ID"], "customerid": order["CustomerId"], "ordervalue": order["OrderValue"],
                               "requesteddeliverydate": order["RequestedDeliveryDate"], "committeddeliverydate": order["CommittedDeliveryDate"],
                               "requestedshipdate": order["RequestShipDate"], "committedshipdate": order["CommittedShipDate"],
                               "lineid": line["ID"], "productid": line["ProductId"], "quantity": line["Quantity"], "value": line["Value"]})
    open_purchase = []
    for line in read("purchaseOrderLines"):
        order = purchase_orders.get(line["OrderId"])
        if order and order["Status"] == "Open":
            open_purchase.append({"orderid": order["ID"], "supplierid": order["SupplierId"], "ordervalue": order["OrderValue"],
                                  "requesteddeliverydate": order["RequestedDeliveryDate"], "lineid": line["ID"],
                                  "productid": line["ProductId"], "quantity": line["Quantity"]})
    return {
        "facts": [{key.lower(): value for key, value in fact.items()} for fact in score_supplier_facts(dataset)],
        "inventory": [{"uid": r["id"], "siteLocationId": r["LocationId"], "productid": r["ProductId"], "quantity": r["Quantity"],
                       "quantityuom": r["UoM"], "expirationdate": r["ExpirationDate"]} for r in read("productInventory") if float(r["Quantity"] or 0) > 0],
        "products": [{"uid": r["ID"], "name": r["Name"], "type": r["Type"], "productcategory": r["Category"], "productfamily": r["Family"]} for r in read("products")],
        "bom": bom,
        "guardrails": [{key.lower(): value for key, value in row.items()} for row in _rows(ROOT / "data" / "swap-guardrails.csv")],
        "openSales": open_sales,
        "openPurchase": open_purchase,
        "demandPlan": [{"productid": r["Product"], "locationid": r["Location"], "startdate": r["StartDate"],
                        "timeframedays": r["PeriodLength"], "quantity": r["Quantity"]} for r in read("demandPlan")],
        "supplyShipments": [],
        "supplyLines": [],
        "issues": [],
    }
