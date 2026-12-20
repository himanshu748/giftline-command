#!/usr/bin/env python3
"""Giftline Command control-tower API and static web server.

The service is deliberately thin around SCO: every business read comes from the
native SC_Data tables or Giftline's DeepSee fact table inside the running SCO
instance. Python is used for the decision engine and operator experience, not as
a replacement database.
"""

from __future__ import annotations

import base64
import datetime as dt
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import swap_desk

ROOT = Path(__file__).resolve().parent
WEB = ROOT.parent / "web"
AS_OF = dt.date(2026, 12, 11)
CACHE_SECONDS = 30

IRIS_URL = os.environ.get("IRIS_URL", "http://127.0.0.1:52773").rstrip("/")
PUBLIC_IRIS_URL = os.environ.get("PUBLIC_IRIS_URL", "http://127.0.0.1:52773").rstrip("/")
IRIS_USER = os.environ.get("GIFTLINE_IRIS_USER", "giftline")
IRIS_PASSWORD = os.environ.get("GIFTLINE_IRIS_PASSWORD", "")
PORT = int(os.environ.get("PORT", "8080"))


def parse_day(value: object) -> dt.date | None:
    if value in (None, ""):
        return None
    text = str(value)[:19]
    try:
        return dt.datetime.fromisoformat(text).date() if " " in text else dt.date.fromisoformat(text[:10])
    except ValueError:
        return None


def number(value: object) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


class Iris:
    def __init__(self) -> None:
        token = base64.b64encode(f"{IRIS_USER}:{IRIS_PASSWORD}".encode()).decode()
        self.headers = {
            "Authorization": "Basic " + token,
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        self.query_url = IRIS_URL + "/api/atelier/v1/SC/action/query"

    def query(self, sql: str, parameters: list[object] | None = None) -> list[dict[str, Any]]:
        payload = json.dumps({"query": sql, "parameters": parameters or []}).encode()
        request = urllib.request.Request(self.query_url, data=payload, headers=self.headers)
        with urllib.request.urlopen(request, timeout=30) as response:
            body = json.loads(response.read())
        errors = (body.get("status") or {}).get("errors") or []
        if errors:
            raise RuntimeError("IRIS SQL failed: " + json.dumps(errors[:2]))
        rows = (body.get("result") or {}).get("content") or []
        return [{str(key).lower(): value for key, value in row.items()} for row in rows]

    def get_json(self, path: str) -> Any:
        request = urllib.request.Request(IRIS_URL + path, headers=self.headers)
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.loads(response.read())

    def get_text(self, path: str) -> str:
        headers = dict(self.headers, Accept="text/html")
        request = urllib.request.Request(IRIS_URL + path, headers=headers)
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.read().decode("utf-8")


class Snapshot:
    def __init__(self) -> None:
        self.created = 0.0
        self.report: dict[str, Any] | None = None
        self.error: str | None = None


SNAPSHOT = Snapshot()
IRIS = Iris()

# GET-only Giftline.REST routes the control tower may forward without an IRIS login.
IRIS_READ_ROUTES = {
    "/health",
    "/openapi.json",
    "/next-lot",
    "/supplier-facts",
    "/swap-desk",
    "/bi/suppliers",
    "/bi/purchase-orders",
    "/bi/swap-desk",
    "/bi/inventory-expiry",
    "/bi/humidity",
}


def fetch_data() -> dict[str, list[dict[str, Any]]]:
    return {
        "facts": IRIS.query("SELECT supplierId,supplierName,requestedDue,requestedOnTime,committedDue,committedOnTime,orderValue,openRiskValue,daysLate,requestedBucket,committedBucket FROM Giftline.SupplierFact"),
        "inventory": IRIS.query("SELECT uid,siteLocationId,productId,quantity,quantityUom,expirationDate FROM SC_Data.ProductInventory WHERE quantity>0"),
        "products": IRIS.query("SELECT uid,name,type,productCategory,productFamily FROM SC_Data.Product"),
        "bom": IRIS.query("SELECT uid,productId,itemId,quantity,isAlternate,substituteFor FROM SC_Data.BOM"),
        "guardrails": IRIS.query("SELECT recipeId,signOff,labelChange,storeNote FROM Giftline.SwapRecipe"),
        "openSales": IRIS.query("SELECT o.uid AS orderId,o.customerId,o.orderValue,o.requestedDeliveryDate,o.committedDeliveryDate,o.requestedShipDate,o.committedShipDate,l.uid AS lineId,l.productId,l.quantity,l.value FROM SC_Data.SalesOrder o JOIN SC_Data.SalesOrderLine l ON l.salesOrderId=o.uid WHERE o.orderStatus='Open'"),
        "demandPlan": IRIS.query("SELECT productId,locationId,startDate,timeFrameDays,quantity FROM SC_Data.DemandPlan"),
        "openPurchase": IRIS.query("SELECT po.uid AS orderId,po.supplierId,po.orderValue,po.requestedDeliveryDate,pol.uid AS lineId,pol.productId,pol.quantity FROM SC_Data.PurchaseOrder po JOIN SC_Data.PurchaseOrderLine pol ON pol.purchaseOrderId=po.uid WHERE po.orderStatus='Open'"),
        "supplyShipments": IRIS.query("SELECT uid,supplierId,status,updatedEta,estimatedTimeOfArrival,deliveredDateTime,requestedTimeOfArrival,committedTimeOfArrival FROM SC_Data.SupplyShipment"),
        "supplyLines": IRIS.query("SELECT supplyShipmentId,purchaseOrderId,purchaseOrderLineId,productId,quantityShipped FROM SC_Data.SupplyShipmentLine"),
        "issues": IRIS.query("SELECT uid,status,source,severity,urgency,issueCategory,description,impactedObjectId,impactedObjectType,issueData FROM SC_Data.Issue WHERE status='open'"),
    }


def supplier_summary(facts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for fact in facts:
        grouped[str(fact["supplierid"])].append(fact)
    rows = []
    for supplier, items in grouped.items():
        requested_due = sum(number(x["requesteddue"]) for x in items)
        committed_due = sum(number(x["committeddue"]) for x in items)
        requested_on = sum(number(x["requestedontime"]) for x in items)
        committed_on = sum(number(x["committedontime"]) for x in items)
        rows.append({
            "supplierId": supplier,
            "supplierName": items[0].get("suppliername") or supplier,
            "orders": len(items),
            "requestedDue": int(requested_due),
            "requestedOnTime": int(requested_on),
            "requestedOnTimePercent": round(100 * requested_on / requested_due, 1) if requested_due else None,
            "committedDue": int(committed_due),
            "committedOnTime": int(committed_on),
            "committedOnTimePercent": round(100 * committed_on / committed_due, 1) if committed_due else None,
            "openRiskValue": round(sum(number(x["openriskvalue"]) for x in items), 2),
            "lateOrders": sum(1 for x in items if x.get("requestedbucket") == "late"),
            "incompleteOrders": sum(1 for x in items if x.get("requestedbucket") == "incomplete"),
        })
    return sorted(rows, key=lambda row: row["openRiskValue"], reverse=True)


def product_index(products: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {str(row["uid"]): row for row in products}


def expiry_analysis(inventory: list[dict[str, Any]], products: dict[str, dict[str, Any]]) -> dict[str, Any]:
    buckets = {"expired": 0.0, "within21Days": 0.0, "days22To45": 0.0, "healthy": 0.0}
    by_product: dict[str, dict[str, Any]] = {}
    lots = []
    for row in inventory:
        expires = parse_day(row.get("expirationdate"))
        qty = number(row.get("quantity"))
        sku = str(row.get("productid"))
        if not expires:
            continue
        days = (expires - AS_OF).days
        bucket = "expired" if days < 0 else "within21Days" if days <= 21 else "days22To45" if days <= 45 else "healthy"
        buckets[bucket] += qty
        item = by_product.setdefault(sku, {"sku": sku, "name": products.get(sku, {}).get("name", sku), "category": products.get(sku, {}).get("productcategory", ""), "expired": 0.0, "within21Days": 0.0, "days22To45": 0.0, "healthy": 0.0, "total": 0.0})
        item[bucket] += qty
        item["total"] += qty
        lots.append({"lotId": row.get("uid"), "sku": sku, "name": item["name"], "quantity": qty, "expiresAt": expires.isoformat(), "daysToExpiry": days})
    risky = sorted((x for x in by_product.values() if x["expired"] or x["within21Days"] or x["days22To45"]), key=lambda x: (x["expired"] + x["within21Days"], x["total"]), reverse=True)
    return {"buckets": buckets, "products": risky[:12], "lots": sorted(lots, key=lambda x: x["daysToExpiry"])[:20]}


def demand_shortages(open_sales: list[dict[str, Any]], bom: list[dict[str, Any]], inventory: list[dict[str, Any]], products: dict[str, dict[str, Any]]) -> dict[str, Any]:
    recipes: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in bom:
        recipes[str(row["productid"])].append(row)

    usable: dict[str, float] = defaultdict(float)
    for row in inventory:
        expires = parse_day(row.get("expirationdate"))
        if expires and expires >= AS_OF + dt.timedelta(days=22):
            usable[str(row["productid"])] += number(row.get("quantity"))

    orders: dict[str, dict[str, Any]] = {}
    for line in open_sales:
        order_id = str(line["orderid"])
        order = orders.setdefault(order_id, {"revenue": number(line.get("ordervalue")) or number(line.get("value")), "lines": []})
        order["lines"].append(line)

    demand: dict[str, float] = defaultdict(float)
    exposure: dict[str, float] = defaultdict(float)
    affected_orders: dict[str, set[str]] = defaultdict(set)
    for order_id, order in orders.items():
        order_revenue = number(order["revenue"])
        exposed_for_order: set[str] = set()
        for line in order["lines"]:
            for component in recipes.get(str(line["productid"]), []):
                if str(component.get("isalternate")) in {"1", "true", "True"}:
                    continue
                sku = str(component["itemid"])
                required = number(line["quantity"]) * number(component["quantity"])
                demand[sku] += required
                exposed_for_order.add(sku)
                affected_orders[sku].add(order_id)
        for sku in exposed_for_order:
            exposure[sku] += order_revenue

    order_count = len(orders)
    revenue_total = sum(number(order["revenue"]) for order in orders.values())

    shortages = []
    for sku, required in demand.items():
        available = usable.get(sku, 0.0)
        if required > available:
            shortage = required - available
            shortages.append({
                "sku": sku,
                "name": products.get(sku, {}).get("name", sku),
                "requiredUnits": round(required, 2),
                "usableUnits": round(available, 2),
                "shortUnits": round(shortage, 2),
                "fillRatePercent": round(100 * available / required, 1) if required else 100,
                "revenueAtStake": round(exposure[sku], 2),
                "affectedOrders": len(affected_orders[sku]),
            })
    return {
        "openOrders": order_count,
        "openRevenue": round(revenue_total, 2),
        "shortages": sorted(shortages, key=lambda row: row["revenueAtStake"], reverse=True),
    }


def inbound_analysis(open_purchase: list[dict[str, Any]], supply_lines: list[dict[str, Any]], shipments: list[dict[str, Any]], products: dict[str, dict[str, Any]], supplier_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    shipment = {str(row["uid"]): row for row in shipments}
    supplier = {row["supplierId"]: row for row in supplier_rows}
    inbound: dict[tuple[str, str], dict[str, Any]] = {}
    for line in supply_lines:
        ship = shipment.get(str(line.get("supplyshipmentid")))
        if not ship or ship.get("delivereddatetime"):
            continue
        eta = parse_day(ship.get("updatedeta") or ship.get("estimatedtimeofarrival") or ship.get("committedtimeofarrival") or ship.get("requestedtimeofarrival"))
        key = (str(line.get("purchaseorderid")), str(line.get("productid")))
        row = inbound.setdefault(key, {"units": 0.0, "eta": None, "shipmentStatus": ship.get("status")})
        row["units"] += number(line.get("quantityshipped"))
        if eta and (row["eta"] is None or eta < row["eta"]):
            row["eta"] = eta

    lines = []
    for po in open_purchase:
        key = (str(po["orderid"]), str(po["productid"]))
        movement = inbound.get(key, {"units": 0.0, "eta": None, "shipmentStatus": "not shipped"})
        supplier_id = str(po["supplierid"])
        sup = supplier.get(supplier_id, {})
        due = parse_day(po.get("requesteddeliverydate"))
        eta = movement.get("eta")
        late_projection = None
        if eta and due:
            late_projection = (eta - due).days
        reliability = sup.get("requestedOnTimePercent")
        risk_score = number(po.get("ordervalue")) / max(len([x for x in open_purchase if x["orderid"] == po["orderid"]]), 1)
        if reliability is not None:
            risk_score *= (100 - float(reliability)) / 100
        lines.append({
            "purchaseOrderId": po["orderid"],
            "supplierId": supplier_id,
            "supplierName": sup.get("supplierName", supplier_id),
            "sku": po["productid"],
            "name": products.get(str(po["productid"]), {}).get("name", po["productid"]),
            "orderedUnits": number(po["quantity"]),
            "inboundUnits": round(number(movement.get("units")), 2),
            "dueDate": due.isoformat() if due else None,
            "eta": eta.isoformat() if eta else None,
            "projectedDaysLate": late_projection,
            "shipmentStatus": movement.get("shipmentStatus"),
            "supplierOnTimePercent": reliability,
            "riskScore": round(risk_score, 2),
        })
    return sorted(lines, key=lambda row: (row["projectedDaysLate"] or 0, row["riskScore"]), reverse=True)


def humidity_analysis(issues: list[dict[str, Any]], inventory: list[dict[str, Any]], products: dict[str, dict[str, Any]]) -> dict[str, Any]:
    humidity = [row for row in issues if str(row.get("issuecategory", "")).lower() == "warehousehumidity"]
    soft_categories = {"Cookies", "Candy", "Chocolate", "Snacks"}
    exposed: dict[str, float] = defaultdict(float)
    for lot in inventory:
        product = products.get(str(lot["productid"]), {})
        if product.get("productcategory") in soft_categories:
            exposed[str(lot["productid"])] += number(lot.get("quantity"))
    exposed_rows = [{"sku": sku, "name": products.get(sku, {}).get("name", sku), "units": round(qty, 2)} for sku, qty in sorted(exposed.items(), key=lambda x: x[1], reverse=True)]
    parsed = []
    for issue in humidity:
        raw_evidence = issue.get("issuedata") or {}
        if isinstance(raw_evidence, dict):
            evidence = raw_evidence
        else:
            try:
                evidence = json.loads(raw_evidence)
            except (TypeError, ValueError):
                evidence = {}
        hourly = evidence.get("hourlyOutdoorRelativeHumidityPct") or []
        peak = evidence.get("peakOutdoorRelativeHumidityPct")
        if peak is None and hourly:
            peak = max(number(value) for value in hourly)
        parsed.append({"uid": issue.get("uid"), "description": issue.get("description"), "window": evidence.get("window"), "peakOutdoorRelativeHumidityPct": peak, "weatherSource": evidence.get("weatherSource")})
    return {"openIssues": parsed, "softGoodsExposure": exposed_rows[:10], "softUnits": round(sum(exposed.values()), 2)}


def build_actions(suppliers: list[dict[str, Any]], expiry: dict[str, Any], demand: dict[str, Any], inbound: list[dict[str, Any]], humidity: dict[str, Any]) -> list[dict[str, Any]]:
    actions = []
    if humidity["openIssues"] and humidity["softUnits"]:
        issue = humidity["openIssues"][0]
        top = humidity["softGoodsExposure"][:3]
        actions.append({
            "type": "PROTECT",
            "priority": 98,
            "title": "Cover and move soft goods before the humid window",
            "impact": f"{int(humidity['softUnits']):,} soft-good units exposed",
            "owner": "Warehouse floor lead",
            "evidence": [f"SCO issue {issue['uid']}", f"Peak outdoor RH {issue.get('peakOutdoorRelativeHumidityPct')}%", ", ".join(f"{x['name']} ({int(x['units']):,})" for x in top)],
            "nextStep": "Move cookies, candy and chocolate away from drafty doors; cover remaining pallets before the first high-humidity hour.",
        })
    for shortage in demand["shortages"][:2]:
        actions.append({
            "type": "UNBLOCK",
            "priority": 90,
            "title": f"Unblock {shortage['name']} for open gift-basket orders",
            "impact": f"${shortage['revenueAtStake']:,.0f} revenue exposure; {shortage['shortUnits']:,.0f} units short",
            "owner": "Procurement planner",
            "evidence": [f"Fill rate {shortage['fillRatePercent']}%", f"{shortage['affectedOrders']} open sales orders need this component"],
            "nextStep": "Expedite the earliest inbound receipt, then reallocate usable FEFO stock to the oldest due orders.",
        })
    for shipment in inbound[:1]:
        if shipment["projectedDaysLate"] and shipment["projectedDaysLate"] > 0:
            actions.append({
                "type": "EXPEDITE",
                "priority": 82,
                "title": f"Call {shipment['supplierName']} about {shipment['name']}",
                "impact": f"ETA is {shipment['projectedDaysLate']} days after the requested delivery date",
                "owner": "Supplier manager",
                "evidence": [f"PO {shipment['purchaseOrderId'][:8]}…", f"Supplier requested-date on-time rate {shipment['supplierOnTimePercent']}%", f"ETA {shipment['eta']} vs due {shipment['dueDate']}"],
                "nextStep": "Ask for a recovery date or partial shipment; escalate if the answer misses the packing cutoff.",
            })
        elif shipment["shipmentStatus"] == "not shipped":
            actions.append({
                "type": "EXPEDITE",
                "priority": 82,
                "title": f"Get a shipment commitment from {shipment['supplierName']}",
                "impact": f"{shipment['orderedUnits']:,.0f} units of {shipment['name']} have no registered inbound movement",
                "owner": "Supplier manager",
                "evidence": [f"PO {shipment['purchaseOrderId'][:8]}…", f"Supplier requested-date on-time rate {shipment['supplierOnTimePercent']}%", f"Due {shipment['dueDate']}"],
                "nextStep": "Request a firm ship date and carrier booking today; do not wait for the promise date to become another late receipt.",
            })
    for product in expiry["products"][:2]:
        risky_units = product["expired"] + product["within21Days"]
        if risky_units:
            actions.append({
                "type": "PICK",
                "priority": 74,
                "title": f"Force FEFO rotation for {product['name']}",
                "impact": f"{int(risky_units):,} units expired or inside the 21-day no-ship window",
                "owner": "Shift supervisor",
                "evidence": [f"Expired {int(product['expired']):,}; critical {int(product['within21Days']):,}", "Native /next-lot API enforces the same three-week rule"],
                "nextStep": "Print replacement pick labels and audit any pallet already staged for packing.",
            })
    if suppliers:
        worst = min((row for row in suppliers if row["requestedDue"]), key=lambda row: row["requestedOnTimePercent"] or 100)
        actions.append({
            "type": "REVIEW",
            "priority": 68,
            "title": f"Review {worst['supplierName']} before placing next week's orders",
            "impact": f"{worst['requestedOnTimePercent']}% requested-date on-time across {worst['requestedDue']} due orders",
            "owner": "Category manager",
            "evidence": [f"${worst['openRiskValue']:,.0f} purchase value still at risk", f"{worst['lateOrders']} late and {worst['incompleteOrders']} incomplete requested orders"],
            "nextStep": "Split safety-critical components to a more reliable supplier or increase coverage for the final holiday week.",
        })
    return sorted(actions, key=lambda row: row["priority"], reverse=True)[:8]


def swap_inputs(data: dict[str, list[dict[str, Any]]], products: dict[str, dict[str, Any]]) -> dict[str, Any]:
    return {
        "bom": data["bom"],
        "inventory": data["inventory"],
        "open_sales": data["openSales"],
        "open_purchase": data["openPurchase"],
        "facts": data["facts"],
        "products": products,
        "demand_plan": data["demandPlan"],
        "guardrails": data.get("guardrails") or [],
        "as_of": AS_OF,
    }


def swap_action(swap: dict[str, Any]) -> dict[str, Any] | None:
    cards = swap.get("cards") or []
    net = swap["comparison"]["netRevenueProtected"]
    if not cards or net <= 0:
        return None
    top = cards[0]
    change = "; ".join(f"{s['withName']} for {s['replaceName']}" for s in top["swaps"])
    buyer = [card for card in cards if card.get("signOff") == "buyer"]
    labels = [card for card in cards if card.get("labelChange")]
    note = " ".join(dict.fromkeys(s.get("storeNote", "") for s in top["swaps"] if s.get("storeNote")))
    if top.get("signOff") == "buyer":
        owner, verb = "Buyer (price and premium line sign-off), then Sam and packing lead", "Get buyer sign-off on"
    else:
        owner, verb = "Sam (recipe change) and packing lead", "Approve"
    next_step = "Send the store note, then print the swap pick list for the first pack date."
    if top.get("labelChange"):
        next_step = "Print the updated contents card, send the store note, then print the swap pick list for the first pack date."
    return {
        "type": "SWAP",
        "priority": 94,
        "title": f"{verb} the {top['productName']} swap: {change}",
        "impact": f"${net:,.0f} of forecast basket revenue packable instead of stuck; {int(swap['comparison']['agedOutUnitsWithoutSwaps'] - swap['comparison']['agedOutUnitsWithSwaps']):,} fewer units aging out",
        "owner": owner,
        "evidence": [
            f"{len(cards)} swap recipes from SC_Data.BOM alternates, guardrails from Giftline.SwapRecipe",
            f"Auto-approved: {len(cards) - len(buyer)}. Buyer sign-off: {len(buyer)}. New contents card: {len(labels)}",
            f"First swapped pack {top['firstShip']}, {int(top['baskets']):,} baskets",
            "Every swapped lot stays sellable 21 days past its ship date",
        ],
        "nextStep": (f"Store note: {note} " if note else "") + next_step,
    }


def approval_scenarios(inputs: dict[str, Any]) -> list[dict[str, Any]]:
    """Replan without one recipe permission at a time, keeping all other inputs fixed."""
    products = inputs["products"]
    bom = inputs["bom"]
    scenarios = []
    for rule in bom:
        if not swap_desk._is_alternate(rule) or not rule.get("substitutefor"):
            continue
        remaining = [row for row in bom if row["uid"] != rule["uid"]]
        summary = swap_desk.swap_plan(**dict(inputs, bom=remaining))["summary"]
        scenarios.append({
            "id": rule["uid"],
            "basket": products.get(rule["productid"], {}).get("name") or rule["productid"],
            "substitute": products.get(rule["itemid"], {}).get("name") or rule["itemid"],
            "original": products.get(rule["substitutefor"], {}).get("name") or rule["substitutefor"],
            "unpackedValue": summary["stillBlockedRevenue"],
            "forecastShort": summary["forecastBasketsUnpacked"],
            "storeLinesReady": summary["storeOrderLinesPackable"],
        })
    return sorted(scenarios, key=lambda row: (-row["unpackedValue"], row["id"]))


def build_report() -> dict[str, Any]:
    data = fetch_data()
    products = product_index(data["products"])
    suppliers = supplier_summary(data["facts"])
    expiry = expiry_analysis(data["inventory"], products)
    demand = demand_shortages(data["openSales"], data["bom"], data["inventory"], products)
    inbound = inbound_analysis(data["openPurchase"], data["supplyLines"], data["supplyShipments"], products, suppliers)
    humidity = humidity_analysis(data["issues"], data["inventory"], products)
    inputs = swap_inputs(data, products)
    swap = swap_desk.compare(**inputs)
    actions = build_actions(suppliers, expiry, demand, inbound, humidity)
    extra = swap_action(swap)
    if extra:
        actions = sorted(actions + [extra], key=lambda row: row["priority"], reverse=True)[:8]
    return {
        "generatedAt": dt.datetime.now(dt.timezone.utc).isoformat(),
        "scenarioAsOf": AS_OF.isoformat(),
        "headline": {
            "openRevenue": demand["openRevenue"],
            "openOrders": demand["openOrders"],
            "componentShortages": len(demand["shortages"]),
            "softUnitsAtHumidityRisk": humidity["softUnits"],
            "supplierRiskValue": round(sum(row["openRiskValue"] for row in suppliers), 2),
            "criticalUnits": round(expiry["buckets"]["expired"] + expiry["buckets"]["within21Days"], 2),
        },
        "actions": actions,
        "suppliers": suppliers,
        "expiry": expiry,
        "demand": demand,
        "inbound": inbound[:20],
        "humidity": humidity,
        "swapDesk": {
            "approvalScenarios": approval_scenarios(inputs),
            "summary": swap["summary"],
            "comparison": swap["comparison"],
            "cards": swap["cards"][:8],
            "stillBlocked": swap["stillBlocked"][:6],
            "supplierSlipDays": swap["supplierSlipDays"],
            "rules": swap["rules"],
        },
        "nativeProof": {
            "cube": "GiftlineSupplierPerformance",
            "businessKpis": ["GiftlineRequestedOnTimePercent", "GiftlineCommittedOnTimePercent", "GiftlineOpenSupplierRiskValue", "GiftlineDampHoursAhead"],
            "restApi": "/giftline/next-lot?sku=PART002&location=LOC-WARE-001&asOf=2026-12-11",
            "autoDocs": "/giftline/docs",
            "openApi": "/giftline/openapi.json",
            "biEndpoints": ["/api/bi/suppliers", "/api/bi/purchase-orders", "/api/bi/swap-desk", "/api/bi/inventory-expiry", "/api/bi/humidity"],
            "issueCategory": "WarehouseHumidity",
            "swapRules": "SC_Data.BOM rows with isAlternate=1 and substituteFor",
            "swapGuardrails": "Giftline.SwapRecipe (own dataset: signOff, labelChange, storeNote per recipe)",
            "sourceTables": len(data["facts"]),
        },
    }


def report() -> dict[str, Any]:
    now = time.monotonic()
    if SNAPSHOT.report is not None and now - SNAPSHOT.created < CACHE_SECONDS:
        return SNAPSHOT.report
    try:
        SNAPSHOT.report = build_report()
        SNAPSHOT.error = None
        SNAPSHOT.created = now
    except Exception as exc:
        SNAPSHOT.error = str(exc)
        if SNAPSHOT.report is None:
            raise
    assert SNAPSHOT.report is not None
    result = dict(SNAPSHOT.report)
    if SNAPSHOT.error:
        result["staleBecause"] = SNAPSHOT.error
    return result


PROMISE_CACHE: dict[str, Any] = {"at": 0.0, "body": None}


def promise_report(runs: int) -> dict[str, Any]:
    now = time.monotonic()
    cached = PROMISE_CACHE["body"]
    if cached is not None and cached.get("runs") == runs and now - PROMISE_CACHE["at"] < 600:
        return cached
    data = fetch_data()
    body = swap_desk.promise_confidence(**swap_inputs(data, product_index(data["products"])), runs=runs)
    PROMISE_CACHE.update(at=now, body=body)
    return body


class Handler(SimpleHTTPRequestHandler):
    def translate_path(self, path: str) -> str:
        clean = urllib.parse.unquote(urllib.parse.urlparse(path).path)
        if clean in ("/", ""):
            return str(WEB / "index.html")
        return str(WEB / clean.lstrip("/"))

    def log_message(self, fmt: str, *args: object) -> None:
        return

    def send_json(self, payload: object, status: int = 200) -> None:
        raw = json.dumps(payload, indent=2).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/monday":
            try:
                self.send_json(report())
            except Exception as exc:
                self.send_json({"error": "iris_unavailable", "message": str(exc)}, 503)
            return
        if parsed.path == "/api/promise":
            query = urllib.parse.parse_qs(parsed.query)
            try:
                runs = max(5, min(200, int((query.get("runs") or ["40"])[0])))
            except ValueError:
                runs = 40
            try:
                self.send_json(promise_report(runs))
            except Exception as exc:
                self.send_json({"error": "iris_unavailable", "message": str(exc)}, 503)
            return
        if parsed.path == "/api/next-lot":
            query = urllib.parse.parse_qs(parsed.query)
            sku = (query.get("sku") or ["PART002"])[0]
            location = (query.get("location") or ["LOC-WARE-001"])[0]
            as_of = (query.get("asOf") or [AS_OF.isoformat()])[0]
            params = {"sku": sku, "location": location, "asOf": as_of}
            if query.get("minDays"):
                params["minDays"] = query["minDays"][0]
            path = "/giftline/next-lot?" + urllib.parse.urlencode(params)
            try:
                self.send_json(IRIS.get_json(path))
            except urllib.error.HTTPError as exc:
                try:
                    payload = json.loads(exc.read())
                except Exception:
                    payload = {"error": "iris_error"}
                self.send_json(payload, exc.code)
            except Exception as exc:
                self.send_json({"error": "iris_unavailable", "message": str(exc)}, 503)
            return
        if parsed.path == "/api/docs":
            # The interactive DPI-I-767 explorer, served through the control tower so it
            # opens without an IRIS login. "Try it" calls go to the read-only /api/iris proxy.
            try:
                page = IRIS.get_text("/giftline/docs").replace('"/giftline/openapi.json"', '"/api/openapi.json"').replace("'/giftline/openapi.json'", "'/api/openapi.json'")
            except Exception as exc:
                self.send_json({"error": "iris_unavailable", "message": str(exc)}, 503)
                return
            raw = page.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)
            return
        if parsed.path.startswith("/api/iris/") and parsed.path[len("/api/iris"):] in IRIS_READ_ROUTES:
            iris_path = "/giftline" + parsed.path[len("/api/iris"):]
            if parsed.query:
                iris_path += "?" + parsed.query
            try:
                self.send_json(IRIS.get_json(iris_path))
            except urllib.error.HTTPError as exc:
                try:
                    payload = json.loads(exc.read())
                except Exception:
                    payload = {"error": "iris_error"}
                self.send_json(payload, exc.code)
            except Exception as exc:
                self.send_json({"error": "iris_unavailable", "message": str(exc)}, 503)
            return
        if parsed.path in (
            "/api/bi/suppliers",
            "/api/bi/purchase-orders",
            "/api/bi/swap-desk",
            "/api/bi/inventory-expiry",
            "/api/bi/humidity",
            "/api/openapi.json",
        ):
            iris_path = "/giftline" + parsed.path[len("/api"):]
            if parsed.query:
                iris_path += "?" + parsed.query
            try:
                payload = IRIS.get_json(iris_path)
                if parsed.path == "/api/openapi.json" and isinstance(payload, dict) and "servers" in payload:
                    payload["servers"] = [
                        {"url": "/api/iris", "description": "Read-only proxy through the control tower (no IRIS login)"},
                        {"url": f"{PUBLIC_IRIS_URL}/giftline", "description": "InterSystems IRIS %CSP.REST dispatch (HTTP basic auth)"},
                    ]
                self.send_json(payload)
            except urllib.error.HTTPError as exc:
                try:
                    payload = json.loads(exc.read())
                except Exception:
                    payload = {"error": "iris_error"}
                self.send_json(payload, exc.code)
            except Exception as exc:
                self.send_json({"error": "iris_unavailable", "message": str(exc)}, 503)
            return
        if parsed.path == "/api/health":
            self.send_json({"ok": True, "iris": IRIS_URL})
            return
        if parsed.path not in ("/", "/index.html", "/app.js", "/styles.css"):
            self.send_error(404)
            return
        super().do_GET()


def main() -> None:
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"Giftline Command listening on {PORT}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
