"""Score CrunchCo purchase orders into Giftline supplier-performance facts.

The scorer is deliberately order-centric: a purchase order is on time only when
every active line is fully received by the target date. Receipt quantities are
matched back to their exact order line, shipment, SKU, destination and line
number by the immutable ids in the contest snapshot.
"""

from __future__ import annotations

import csv
import datetime as dt
from collections import defaultdict
from pathlib import Path
from typing import Iterable

SNAPSHOT_DATE = dt.date(2026, 12, 11)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def parse_day(value: str | None) -> dt.date | None:
    if not value:
        return None
    return dt.datetime.fromisoformat(value).date() if " " in value else dt.date.fromisoformat(value)


def parse_moment(value: str | None) -> dt.datetime | None:
    return dt.datetime.fromisoformat(value) if value else None


def bucket(target: dt.date | None, completed: dt.datetime | None, as_of: dt.date) -> str:
    if target is None:
        return "unknown"
    if target > as_of:
        return "future"
    if completed is None:
        return "incomplete"
    return "late" if completed.date() > target else "onTime"


def score_supplier_facts(dataset: Path, as_of: dt.date = SNAPSHOT_DATE) -> list[dict[str, object]]:
    purchase_orders = {row["ID"]: row for row in read_csv(dataset / "purchaseOrders.csv")}
    suppliers = {row["ID"]: row for row in read_csv(dataset / "suppliers.csv")}
    shipments = {row["ID"]: row for row in read_csv(dataset / "supplyShipments.csv")}

    lines_by_order: dict[str, list[dict[str, str]]] = defaultdict(list)
    for line in read_csv(dataset / "purchaseOrderLines.csv"):
        lines_by_order[line["OrderId"]].append(line)

    receipts: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for line in read_csv(dataset / "supplyShipmentLines.csv"):
        receipts[(line["OrderId"], line["OrderLineId"])].append(line)

    facts: list[dict[str, object]] = []
    for order_id, order in purchase_orders.items():
        ordered_lines = [line for line in lines_by_order.get(order_id, []) if float(line.get("Quantity") or 0) > 0]
        line_completions: list[dt.datetime] = []
        commitment_candidates: list[dt.datetime] = []

        for line in ordered_lines:
            required = float(line["Quantity"])
            events: list[tuple[dt.datetime, float]] = []
            for receipt in receipts.get((order_id, line["ID"]), []):
                shipment = shipments.get(receipt["ShipmentId"])
                if not shipment:
                    continue
                committed = parse_moment(shipment.get("CommittedDeliveryDate"))
                if committed:
                    commitment_candidates.append(committed)
                delivered = parse_moment(shipment.get("DeliveryDate"))
                shipped = parse_moment(shipment.get("ShipDate"))
                if (
                    shipment.get("Status") == "Delivered"
                    and delivered
                    and delivered.date() <= as_of
                    and (not shipped or shipped <= delivered)
                ):
                    quantity = float(receipt.get("Quantity") or 0)
                    if quantity > 0:
                        events.append((delivered, quantity))

            received = 0.0
            completed_at = None
            for moment, quantity in sorted(events):
                received += quantity
                if received >= required:
                    completed_at = moment
                    break
            if completed_at:
                line_completions.append(completed_at)

        completed = max(line_completions) if ordered_lines and len(line_completions) == len(ordered_lines) else None
        requested = parse_day(order.get("RequestedDeliveryDate"))
        committed_day = max(commitment_candidates).date() if commitment_candidates else None
        requested_bucket = bucket(requested, completed, as_of)
        committed_bucket = bucket(committed_day, completed, as_of)
        value = float(order.get("OrderValue") or 0)
        unfinished = requested_bucket in {"late", "incomplete"} or committed_bucket in {"late", "incomplete"}
        days_late = 0.0
        if completed and requested and completed.date() > requested:
            days_late = float((completed.date() - requested).days)
        supplier = suppliers.get(order.get("SupplierId", ""), {})

        facts.append(
            {
                "snapshotDate": as_of.isoformat(),
                "purchaseOrderId": order_id,
                "supplierId": order.get("SupplierId") or "(unassigned)",
                "supplierName": supplier.get("Name") or order.get("SupplierId") or "(unassigned)",
                "requestedDue": int(requested_bucket in {"onTime", "late", "incomplete"}),
                "requestedOnTime": int(requested_bucket == "onTime"),
                "committedDue": int(committed_bucket in {"onTime", "late", "incomplete"}),
                "committedOnTime": int(committed_bucket == "onTime"),
                "requestedBucket": requested_bucket,
                "committedBucket": committed_bucket,
                "orderValue": round(value, 2),
                "openRiskValue": round(value if unfinished else 0.0, 2),
                "daysLate": days_late,
                "completedDate": completed.date().isoformat() if completed else "",
            }
        )
    return facts


def supplier_rollup(facts: Iterable[dict[str, object]]) -> dict[str, dict[str, object]]:
    grouped: dict[str, list[dict[str, object]]] = defaultdict(list)
    for fact in facts:
        grouped[str(fact["supplierId"])].append(fact)
    result = {}
    for supplier, rows in grouped.items():
        requested_due = sum(int(row["requestedDue"]) for row in rows)
        committed_due = sum(int(row["committedDue"]) for row in rows)
        result[supplier] = {
            "supplierName": rows[0].get("supplierName") or supplier,
            "purchaseOrders": len(rows),
            "requestedDue": requested_due,
            "requestedOnTime": sum(int(row["requestedOnTime"]) for row in rows),
            "requestedOnTimePercent": round(100 * sum(int(row["requestedOnTime"]) for row in rows) / requested_due, 2) if requested_due else None,
            "committedDue": committed_due,
            "committedOnTime": sum(int(row["committedOnTime"]) for row in rows),
            "committedOnTimePercent": round(100 * sum(int(row["committedOnTime"]) for row in rows) / committed_due, 2) if committed_due else None,
            "openRiskValue": round(sum(float(row["openRiskValue"]) for row in rows), 2),
        }
    return result
