"""Swap Desk: rescue blocked gift baskets with stock that is about to age out.

Two of Sam's problems pull in opposite directions. Late suppliers leave baskets
short of an ingredient, while other ingredients sit in the warehouse until they
cross the three-week no-ship line. Swap Desk joins them into one decision:

1. Every open store-order line is planned in committed-ship-date order against
   real lots (FEFO, a lot must stay sellable for ``min_days`` after the ship
   date) plus open purchase orders, each arriving on its requested date pushed
   back by that supplier's own historical slip (80th percentile of days late).
2. A line that still cannot be packed by its ship date is "blocked".
3. For each blocked line Swap Desk tries the alternate recipes stored in
   ``SC_Data.BOM`` (``isAlternate`` + ``substituteFor``) and picks the swap that
   draws the soonest-expiring sellable lots, so the rescue also burns down stock
   that would otherwise be written off.
4. Every alternate recipe has a guardrail row in Giftline's own table
   ``Giftline.SwapRecipe`` (``data/swap-guardrails.csv``): who signs the swap off
   (``auto`` or ``buyer``), whether the basket's contents card must be reprinted, and
   the note Sam sends to stores. Cards carry those columns, and the action queue routes
   buyer swaps to the buyer instead of the packing floor.

The module is pure standard-library Python and takes rows shaped like the SQL
results the control tower reads from SCO (lower-case column names), so the same
code runs in the service, in the offline tests, and inside IRIS.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Iterable

FAR_FUTURE = dt.date(2100, 1, 1)
TRUE_VALUES = {"1", "true", "yes", "y"}


def _day(value: object) -> dt.date | None:
    if value in (None, ""):
        return None
    text = str(value).strip()[:10]
    try:
        return dt.date.fromisoformat(text)
    except ValueError:
        return None


def _num(value: object) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _is_alternate(row: dict[str, Any]) -> bool:
    return str(row.get("isalternate", "")).strip().lower() in TRUE_VALUES


@dataclass
class Lot:
    lot_id: str
    sku: str
    quantity: float
    expires: dt.date
    available_from: dt.date
    inbound: bool = False
    supplier: str = ""


@dataclass
class Pool:
    """FEFO pool for one SKU."""

    lots: list[Lot] = field(default_factory=list)

    def plan(self, quantity: float, ship: dt.date, min_days: int, pack_lead: int) -> list[tuple[Lot, float]] | None:
        need = quantity
        picks: list[tuple[Lot, float]] = []
        ready_by = ship - dt.timedelta(days=pack_lead)
        sellable_after = ship + dt.timedelta(days=min_days)
        for lot in sorted(self.lots, key=lambda x: (x.expires, x.available_from, x.lot_id)):
            if need <= 1e-9:
                break
            if lot.quantity <= 1e-9 or lot.available_from > ready_by or lot.expires <= sellable_after:
                continue
            take = min(lot.quantity, need)
            picks.append((lot, take))
            need -= take
        return picks if need <= 1e-9 else None


INCOMPLETE_SLIP_DAYS = 14
CHUNK = 10


def supplier_slip_samples(facts: Iterable[dict[str, Any]]) -> dict[str, list[int]]:
    """Each supplier's own history of days late against the requested delivery date.

    Finished orders contribute their real lateness (0 when on time). Orders that were
    due but never fully received count as INCOMPLETE_SLIP_DAYS late, which is more than
    any finished order in the snapshot took, so a supplier that leaves orders open is
    treated as the risk it is.
    """
    samples: dict[str, list[int]] = defaultdict(list)
    for fact in facts:
        bucket = str(fact.get("requestedbucket"))
        supplier = str(fact.get("supplierid"))
        if bucket in {"onTime", "late"}:
            samples[supplier].append(max(0, int(_num(fact.get("dayslate")))))
        elif bucket == "incomplete":
            samples[supplier].append(INCOMPLETE_SLIP_DAYS)
    return {supplier: sorted(values) for supplier, values in samples.items()}


def supplier_slip(facts: Iterable[dict[str, Any]], percentile: float = 0.8) -> dict[str, int]:
    """Planning slip per supplier: the given percentile of its own lateness history."""
    slip = {}
    for supplier, values in supplier_slip_samples(facts).items():
        index = min(len(values) - 1, max(0, round(percentile * (len(values) - 1))))
        slip[supplier] = values[index]
    return slip


def build_pools(inventory: Iterable[dict[str, Any]], open_purchase: Iterable[dict[str, Any]], slip: dict[str, int], as_of: dt.date, po_slip: dict[str, int] | None = None) -> dict[str, Pool]:
    pools: dict[str, Pool] = defaultdict(Pool)
    for row in inventory:
        qty = _num(row.get("quantity"))
        expires = _day(row.get("expirationdate"))
        if qty <= 0 or not expires or expires < as_of:
            continue
        sku = str(row.get("productid"))
        # On-hand stock is already in the warehouse, so it is ready for any ship date.
        pools[sku].lots.append(Lot(str(row.get("uid")), sku, qty, expires, dt.date.min))
    for row in open_purchase:
        qty = _num(row.get("quantity"))
        requested = _day(row.get("requesteddeliverydate"))
        if qty <= 0 or not requested:
            continue
        supplier = str(row.get("supplierid"))
        order = str(row.get("orderid"))
        days_late = po_slip[order] if po_slip is not None and order in po_slip else slip.get(supplier, 0)
        arrives = max(as_of, requested + dt.timedelta(days=days_late))
        sku = str(row.get("productid"))
        pools[sku].lots.append(Lot("PO:" + str(row.get("lineid") or row.get("orderid")), sku, qty, FAR_FUTURE, arrives, True, supplier))
    return pools


def forecast_lines(demand_plan: Iterable[dict[str, Any]], order_lines: list[dict[str, Any]], as_of: dt.date) -> list[dict[str, Any]]:
    """Turn the demand plan into baskets still to be packed, net of orders already placed.

    Each forecast period is sized as the forecast minus the open order units already due
    in that period, prorated for the days of the current period that are left, and then
    spread evenly over the remaining days in packs of at most CHUNK baskets. Its value uses
    the average selling price of that basket on the open orders.
    """
    price_units: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])
    for line in order_lines:
        price_units[line["product"]][0] += line["value"]
        price_units[line["product"]][1] += line["units"]
    result = []
    for row in demand_plan:
        start = _day(row.get("startdate"))
        days = int(_num(row.get("timeframedays")) or 7)
        quantity = _num(row.get("quantity"))
        product = str(row.get("productid"))
        if not start or quantity <= 0:
            continue
        end = start + dt.timedelta(days=days)
        if end <= as_of:
            continue
        remaining = (end - max(start, as_of)).days / days
        ordered = sum(line["units"] for line in order_lines if line["product"] == product and start <= line["ship"] < end)
        net = round(quantity * remaining - ordered)
        if net <= 0:
            continue
        value, units = price_units.get(product, [0.0, 0.0])
        price = value / units if units else 0.0
        # Spread the period over its remaining days in packs of at most CHUNK baskets, so a
        # shortage blocks only the baskets it really blocks, not the whole week.
        first = max(start, as_of)
        day_count = max(1, (end - first).days)
        per_day = [net // day_count + (1 if i < net % day_count else 0) for i in range(day_count)]
        for offset, day_units in enumerate(per_day):
            ship = first + dt.timedelta(days=offset)
            chunk_index = 0
            while day_units > 0:
                take = min(CHUNK, day_units)
                day_units -= take
                chunk_index += 1
                key = f"FORECAST:{product}:{ship.isoformat()}:{chunk_index}"
                result.append({
                    "orderId": f"FORECAST:{product}:{start.isoformat()}",
                    "lineId": key,
                    "customerId": "forecast",
                    "product": product,
                    "units": float(take),
                    "value": round(take * price, 2),
                    "ship": ship,
                    "kind": "forecast",
                })
    return result


def _commit(picks: list[tuple[Lot, float]]) -> None:
    for lot, take in picks:
        lot.quantity -= take


def guardrail_index(rows: Iterable[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Index Giftline.SwapRecipe rows (lower-case column names) by recipe id."""
    index: dict[str, dict[str, Any]] = {}
    for row in rows or ():
        recipe = str(row.get("recipeid") or "").strip()
        if not recipe:
            continue
        sign_off = str(row.get("signoff") or "buyer").strip().lower()
        index[recipe] = {
            "signOff": sign_off if sign_off in {"auto", "buyer"} else "buyer",
            "labelChange": str(row.get("labelchange", "")).strip().lower() in TRUE_VALUES,
            "storeNote": str(row.get("storenote") or ""),
        }
    return index


# A recipe without a guardrail row is never auto-approved.
UNREVIEWED = {"signOff": "buyer", "labelChange": False, "storeNote": "No guardrail on file: the buyer reviews this swap."}


def swap_plan(
    *,
    bom: Iterable[dict[str, Any]],
    inventory: Iterable[dict[str, Any]],
    open_sales: Iterable[dict[str, Any]],
    open_purchase: Iterable[dict[str, Any]],
    facts: Iterable[dict[str, Any]],
    products: dict[str, dict[str, Any]] | None = None,
    as_of: dt.date,
    min_days: int = 21,
    pack_lead: int = 1,
    cliff_days: int = 45,
    use_swaps: bool = True,
    po_slip: dict[str, int] | None = None,
    demand_plan: Iterable[dict[str, Any]] = (),
    guardrails: Iterable[dict[str, Any]] = (),
) -> dict[str, Any]:
    products = products or {}
    rails = guardrail_index(guardrails)
    name = lambda sku: str(products.get(sku, {}).get("name") or sku)  # noqa: E731

    recipes: dict[str, list[tuple[str, float]]] = defaultdict(list)
    alternates: dict[tuple[str, str], list[tuple[str, float, str]]] = defaultdict(list)
    for row in bom:
        product, item, qty = str(row.get("productid")), str(row.get("itemid")), _num(row.get("quantity"))
        if _is_alternate(row):
            replaced = str(row.get("substitutefor") or "")
            if replaced:
                alternates[(product, replaced)].append((item, qty, str(row.get("uid") or "")))
        else:
            recipes[product].append((item, qty))

    slip = supplier_slip(facts)
    pools = build_pools(inventory, open_purchase, slip, as_of, po_slip)
    cliff = as_of + dt.timedelta(days=cliff_days)

    lines = []
    for row in open_sales:
        ship = _day(row.get("committedshipdate")) or _day(row.get("requestedshipdate"))
        if not ship:
            continue
        lines.append({
            "orderId": str(row.get("orderid")),
            "lineId": str(row.get("lineid")),
            "customerId": str(row.get("customerid") or ""),
            "product": str(row.get("productid")),
            "units": _num(row.get("quantity")),
            "value": _num(row.get("value")),
            "ship": max(ship, as_of),
            "kind": "order",
        })
    lines.extend(forecast_lines(demand_plan, lines, as_of))
    # Store orders already promised come first; forecast baskets get what is left.
    lines.sort(key=lambda x: (x["kind"] != "order", x["ship"], x["orderId"], x["lineId"]))

    def plan_recipe(line: dict[str, Any], recipe: list[tuple[str, float]]) -> tuple[list[tuple[Lot, float]] | None, list[str]]:
        """Plan every component of one line; reserve as we go, then roll the reservation back."""
        picks: list[tuple[Lot, float]] = []
        short: list[str] = []
        touched: dict[int, tuple[Lot, float]] = {}
        for sku, per in recipe:
            pool = pools.get(sku)
            got = pool.plan(per * line["units"], line["ship"], min_days, pack_lead) if pool else None
            if got is None:
                short.append(sku)
                continue
            for lot, take in got:
                touched.setdefault(id(lot), (lot, lot.quantity))
                lot.quantity -= take
            picks.extend(got)
        for lot, quantity in touched.values():
            lot.quantity = quantity
        return (picks if not short else None), short

    def try_swaps(line: dict[str, Any]) -> tuple[list[tuple[str, str, float, str]], list[tuple[Lot, float]], float] | None:
        base = recipes.get(line["product"], [])
        options_per_item = [alternates.get((line["product"], sku), []) for sku in line["short"]]
        if not all(options_per_item):
            line["reason"] = "no alternate recipe for " + ", ".join(name(s) for s in line["short"] if not alternates.get((line["product"], s)))
            return None
        best = None
        combos: list[list[tuple[str, str, float, str]]] = [[]]
        for sku, options in zip(line["short"], options_per_item):
            combos = [combo + [(sku, alt, qty, rule)] for combo in combos for alt, qty, rule in options]
        for combo in combos:
            swapped = {sku for sku, _, _, _ in combo}
            alts = {alt for _, alt, _, _ in combo}
            recipe = [(sku, per) for sku, per in base if sku not in swapped] + [(alt, qty) for _, alt, qty, _ in combo]
            picks, _ = plan_recipe(line, recipe)
            if picks is None or not swap_is_surplus(line, alts, picks):
                continue
            cliff_units = sum(take for lot, take in picks if not lot.inbound and lot.expires <= cliff and lot.sku in alts)
            soonest = min((lot.expires for lot, _ in picks if lot.sku in alts), default=FAR_FUTURE)
            score = (-cliff_units, soonest, len(combo))
            if best is None or score < best[0]:
                best = (score, combo, picks, cliff_units)
        if best is None:
            line["reason"] = "alternates exist but their sellable stock is short too"
            return None
        return best[1], best[2], best[3]

    # Planned (original-recipe) demand per ingredient still ahead of the cursor, so a swap
    # never takes stock that a later basket needs for its own recipe.
    ahead: dict[str, list[tuple[dt.date, float]]] = defaultdict(list)
    for future in lines:
        for sku, per in recipes.get(future["product"], []):
            ahead[sku].append((future["ship"], per * future["units"]))

    consumed_ahead: dict[str, int] = defaultdict(int)

    def need_ahead(sku: str, after: dt.date, until: dt.date) -> float:
        return sum(qty for ship, qty in ahead[sku][consumed_ahead[sku]:] if after <= ship <= until)

    def swap_is_surplus(line: dict[str, Any], alts: set[str], picks: list[tuple[Lot, float]]) -> bool:
        for alt in alts:
            pool = pools.get(alt)
            if pool is None:
                return False
            usable = [lot for lot in pool.lots if lot.quantity > 1e-9 and lot.expires > line["ship"] + dt.timedelta(days=min_days)]
            latest = max((lot.expires for lot in usable), default=line["ship"])
            horizon = min(latest - dt.timedelta(days=min_days), line["ship"] + dt.timedelta(days=60))
            on_hand_or_due = sum(lot.quantity for lot in usable if lot.available_from <= horizon)
            taken = sum(take for lot, take in picks if lot.sku == alt)
            if on_hand_or_due - taken < need_ahead(alt, line["ship"], horizon):
                return False
        return True

    # One pass in ship-date order, the way the packing floor works: pack today's baskets
    # with the planned recipe if possible, otherwise with the best swap, before moving on.
    ready: list[dict[str, Any]] = []
    blocked: list[dict[str, Any]] = []
    rescued: list[dict[str, Any]] = []
    still_blocked: list[dict[str, Any]] = []
    for line in lines:
        for sku, _ in recipes.get(line["product"], []):
            consumed_ahead[sku] += 1
        picks, short = plan_recipe(line, recipes.get(line["product"], []))
        if picks is not None:
            _commit(picks)
            ready.append(line)
            continue
        line["short"] = short
        blocked.append(line)
        found = try_swaps(line) if use_swaps else None
        if found is None:
            if not use_swaps:
                line["reason"] = "swaps switched off"
            still_blocked.append(line)
            continue
        combo, picks, cliff_units = found
        _commit(picks)
        alts = {alt for _, alt, _, _ in combo}
        line["swaps"] = [{"replace": sku, "with": alt, "unitsPerBasket": qty, "rule": rule} for sku, alt, qty, rule in combo]
        line["cliffUnitsUsed"] = cliff_units
        line["lots"] = sorted({(lot.lot_id, lot.expires.isoformat()) for lot, _ in picks if lot.sku in alts}, key=lambda x: x[1])
        rescued.append(line)

    grouped: dict[tuple[str, tuple[tuple[str, str], ...]], dict[str, Any]] = {}
    for line in rescued:
        key = (line["product"], tuple((s["replace"], s["with"]) for s in line["swaps"]))
        card = grouped.setdefault(key, {
            "product": line["product"],
            "productName": name(line["product"]),
            "swaps": [{**s, "replaceName": name(s["replace"]), "withName": name(s["with"]), **rails.get(s["rule"], UNREVIEWED)} for s in line["swaps"]],
            "orders": set(),
            "lines": 0,
            "baskets": 0.0,
            "revenue": 0.0,
            "cliffUnitsUsed": 0.0,
            "firstShip": line["ship"],
            "lots": {},
        })
        card["orders"].add(line["orderId"])
        card["lines"] += 1
        card["baskets"] += line["units"]
        card["revenue"] += line["value"]
        card["cliffUnitsUsed"] += line["cliffUnitsUsed"]
        card["firstShip"] = min(card["firstShip"], line["ship"])
        for lot_id, expires in line["lots"]:
            card["lots"][lot_id] = expires
    cards = []
    for card in grouped.values():
        lots = sorted(card.pop("lots").items(), key=lambda x: x[1])
        cards.append({
            **card,
            "signOff": "buyer" if any(s["signOff"] == "buyer" for s in card["swaps"]) else "auto",
            "labelChange": any(s["labelChange"] for s in card["swaps"]),
            "orders": len(card["orders"]),
            "baskets": round(card["baskets"], 2),
            "revenue": round(card["revenue"], 2),
            "cliffUnitsUsed": round(card["cliffUnitsUsed"], 2),
            "firstShip": card["firstShip"].isoformat(),
            "lots": [{"lotId": lot_id, "expiresAt": expires} for lot_id, expires in lots[:5]],
        })
    cards.sort(key=lambda c: c["revenue"], reverse=True)

    blocked_by: dict[str, dict[str, Any]] = {}
    for line in still_blocked:
        for sku in line["short"]:
            row = blocked_by.setdefault(sku, {"sku": sku, "name": name(sku), "lines": 0, "revenue": 0.0, "reason": line["reason"]})
            row["lines"] += 1
            row["revenue"] = round(row["revenue"] + line["value"], 2)

    last_ship = max((line["ship"] for line in lines), default=as_of)
    aged_out = sum(lot.quantity for pool in pools.values() for lot in pool.lots
                   if not lot.inbound and lot.quantity > 1e-9
                   and as_of + dt.timedelta(days=min_days) < lot.expires <= last_ship + dt.timedelta(days=min_days))
    total_value = sum(line["value"] for line in lines)
    return {
        "asOf": as_of.isoformat(),
        "rules": {"minDaysSellable": min_days, "packLeadDays": pack_lead, "cliffDays": cliff_days, "supplierSlipPercentile": 80},
        "supplierSlipDays": dict(sorted(slip.items())),
        "summary": {
            "openLines": len(lines),
            "openRevenue": round(total_value, 2),
            "readyLines": len(ready),
            "blockedLines": len(blocked),
            "blockedRevenue": round(sum(line["value"] for line in blocked), 2),
            "rescuedLines": len(rescued),
            "rescuedRevenue": round(sum(line["value"] for line in rescued), 2),
            "stillBlockedLines": len(still_blocked),
            "stillBlockedRevenue": round(sum(line["value"] for line in still_blocked), 2),
            "cliffUnitsUsed": round(sum(line["cliffUnitsUsed"] for line in rescued), 2),
            "agedOutUnits": round(aged_out, 2),
            "storeOrderLines": sum(1 for line in lines if line["kind"] == "order"),
            "storeOrderLinesPackable": sum(1 for line in ready + rescued if line["kind"] == "order"),
            "forecastBaskets": round(sum(line["units"] for line in lines if line["kind"] == "forecast"), 2),
            "forecastBasketsUnpacked": round(sum(line["units"] for line in still_blocked if line["kind"] == "forecast"), 2),
            "buyerSignOffCards": sum(1 for card in cards if card["signOff"] == "buyer"),
            "labelChangeCards": sum(1 for card in cards if card["labelChange"]),
            "guardrailRows": len(rails),
        },
        "cards": cards,
        "lineStatus": {line["lineId"]: "ready" for line in ready} | {line["lineId"]: "rescued" for line in rescued} | {line["lineId"]: "blocked" for line in still_blocked},
        "lines": {line["lineId"]: {"orderId": line["orderId"], "customerId": line["customerId"], "product": line["product"], "productName": name(line["product"]), "ship": line["ship"].isoformat(), "value": line["value"], "short": [name(s) for s in line.get("short", [])], "kind": line["kind"], "units": line["units"]} for line in lines},
        "stillBlocked": sorted(blocked_by.values(), key=lambda r: r["revenue"], reverse=True),
    }


def promise_confidence(
    *,
    bom: list[dict[str, Any]],
    inventory: list[dict[str, Any]],
    open_sales: list[dict[str, Any]],
    open_purchase: list[dict[str, Any]],
    facts: list[dict[str, Any]],
    products: dict[str, dict[str, Any]] | None = None,
    as_of: dt.date,
    demand_plan: list[dict[str, Any]] = (),  # type: ignore[assignment]
    guardrails: list[dict[str, Any]] = (),  # type: ignore[assignment]
    runs: int = 120,
    seed: int = 1211,
    min_days: int = 21,
    pack_lead: int = 1,
) -> dict[str, Any]:
    """Monte Carlo over supplier slip: how likely is each store order to be packable on time?

    Every run draws, for each open purchase order, a lateness from that supplier's own
    history, then plans all open order lines twice: with the original recipes only and
    with Swap Desk allowed. The result is a promise confidence per order line before and
    after swaps, plus the swaps that carried the most expected revenue. The seed is fixed,
    so the same snapshot always gives the same numbers.
    """
    import random

    rng = random.Random(seed)
    samples = supplier_slip_samples(facts)
    orders = sorted({(str(row.get("orderid")), str(row.get("supplierid"))) for row in open_purchase})
    common = dict(bom=bom, inventory=inventory, open_sales=open_sales, open_purchase=open_purchase, facts=facts,
                  products=products, as_of=as_of, min_days=min_days, pack_lead=pack_lead, demand_plan=demand_plan,
                  guardrails=guardrails)

    ok_plain: dict[str, int] = defaultdict(int)
    ok_swap: dict[str, int] = defaultdict(int)
    card_hits: dict[tuple[str, tuple[tuple[str, str], ...]], dict[str, Any]] = {}
    lines_meta: dict[str, Any] = {}
    plain_revenue_at_risk = 0.0
    swap_revenue_at_risk = 0.0
    for _ in range(runs):
        po_slip = {order: rng.choice(samples.get(supplier) or [0]) for order, supplier in orders}
        plain = swap_plan(**common, use_swaps=False, po_slip=po_slip)
        swapped = swap_plan(**common, use_swaps=True, po_slip=po_slip)
        lines_meta = swapped["lines"]
        for line_id, status in plain["lineStatus"].items():
            if status == "ready":
                ok_plain[line_id] += 1
        for line_id, status in swapped["lineStatus"].items():
            if status in {"ready", "rescued"}:
                ok_swap[line_id] += 1
        plain_revenue_at_risk += plain["summary"]["blockedRevenue"]
        swap_revenue_at_risk += swapped["summary"]["stillBlockedRevenue"]
        for card in swapped["cards"]:
            key = (card["product"], tuple((s["replace"], s["with"]) for s in card["swaps"]))
            hit = card_hits.setdefault(key, {**{k: card[k] for k in ("product", "productName", "swaps")}, "runsUsed": 0, "revenue": 0.0, "baskets": 0.0, "cliffUnitsUsed": 0.0, "lots": {}})
            hit["runsUsed"] += 1
            hit["revenue"] += card["revenue"]
            hit["baskets"] += card["baskets"]
            hit["cliffUnitsUsed"] += card["cliffUnitsUsed"]
            for lot in card["lots"]:
                hit["lots"][lot["lotId"]] = lot["expiresAt"]

    swaps = []
    for hit in card_hits.values():
        lots = sorted(hit.pop("lots").items(), key=lambda x: x[1])
        swaps.append({
            **hit,
            "shareOfRuns": round(hit["runsUsed"] / runs, 3),
            "expectedRevenueRescued": round(hit["revenue"] / runs, 2),
            "expectedBaskets": round(hit["baskets"] / runs, 2),
            "expectedCliffUnitsUsed": round(hit["cliffUnitsUsed"] / runs, 2),
            "lots": [{"lotId": lot_id, "expiresAt": expires} for lot_id, expires in lots[:5]],
        })
        for key in ("revenue", "baskets", "cliffUnitsUsed"):
            swaps[-1].pop(key)
    swaps.sort(key=lambda row: row["expectedRevenueRescued"], reverse=True)

    board = []
    for line_id, meta in lines_meta.items():
        before = ok_plain.get(line_id, 0) / runs
        after = ok_swap.get(line_id, 0) / runs
        if before < 0.95 or after < 0.95:
            board.append({"lineId": line_id, **meta, "confidenceBefore": round(before, 3), "confidenceAfter": round(after, 3)})
    board.sort(key=lambda row: (row["confidenceAfter"], row["ship"], -row["value"]))

    total = sum(meta["value"] for meta in lines_meta.values())
    return {
        "asOf": as_of.isoformat(),
        "runs": runs,
        "seed": seed,
        "method": "Each open PO's lateness is drawn from its supplier's own history (unfinished orders count as %d days late); every run plans all open order lines FEFO, with lots that stay sellable %d days past the ship date." % (INCOMPLETE_SLIP_DAYS, min_days),
        "summary": {
            "openLines": len(lines_meta),
            "openRevenue": round(total, 2),
            "expectedRevenueAtRiskBefore": round(plain_revenue_at_risk / runs, 2),
            "expectedRevenueAtRiskAfter": round(swap_revenue_at_risk / runs, 2),
            "expectedRevenueRescued": round((plain_revenue_at_risk - swap_revenue_at_risk) / runs, 2),
            "linesBelow95Before": sum(1 for line_id in lines_meta if ok_plain.get(line_id, 0) / runs < 0.95),
            "linesBelow95After": sum(1 for line_id in lines_meta if ok_swap.get(line_id, 0) / runs < 0.95),
        },
        "swaps": swaps,
        "promiseBoard": board[:40],
    }


def compare(**kwargs: Any) -> dict[str, Any]:
    """Plan the same snapshot with and without swaps and report the honest net effect.

    A swap can take an ingredient that a later basket needed, so the rescued revenue of
    individual swaps overstates the gain. The net figure compares revenue left unpacked
    in both plans.
    """
    kwargs.pop("use_swaps", None)
    plain = swap_plan(**kwargs, use_swaps=False)
    swapped = swap_plan(**kwargs, use_swaps=True)
    before, after = plain["summary"], swapped["summary"]
    return {
        **swapped,
        "comparison": {
            "revenueUnpackedWithoutSwaps": before["stillBlockedRevenue"],
            "revenueUnpackedWithSwaps": after["stillBlockedRevenue"],
            "netRevenueProtected": round(before["stillBlockedRevenue"] - after["stillBlockedRevenue"], 2),
            "basketLinesUnpackedWithoutSwaps": before["stillBlockedLines"],
            "basketLinesUnpackedWithSwaps": after["stillBlockedLines"],
            "agedOutUnitsWithoutSwaps": before["agedOutUnits"],
            "agedOutUnitsWithSwaps": after["agedOutUnits"],
            "forecastBasketsUnpackedWithoutSwaps": before["forecastBasketsUnpacked"],
            "forecastBasketsUnpackedWithSwaps": after["forecastBasketsUnpacked"],
        },
    }
