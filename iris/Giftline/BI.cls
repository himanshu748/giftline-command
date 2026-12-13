/// Tabular JSON endpoints in Embedded Python for external BI tools (Power BI / Tableau).
/// Every query reads live SC_Data and Giftline tables directly inside InterSystems SCO.
Class Giftline.BI Extends %RegisteredObject
{

ClassMethod Suppliers() As %String [ Language = python ]
{
    import json
    import iris

    sql = (
        "SELECT supplierId, supplierName, COUNT(*), "
        "SUM(requestedDue), SUM(requestedOnTime), SUM(committedDue), SUM(committedOnTime), "
        "SUM(CASE WHEN requestedBucket='late' THEN 1 ELSE 0 END), "
        "SUM(CASE WHEN requestedBucket='incomplete' THEN 1 ELSE 0 END), "
        "SUM(openRiskValue), SUM(orderValue), AVG(CASE WHEN daysLate>0 THEN daysLate ELSE NULL END) "
        "FROM Giftline.SupplierFact "
        "GROUP BY supplierId, supplierName "
        "ORDER BY SUM(openRiskValue) DESC"
    )
    rows = []
    for r in iris.sql.exec(sql):
        req_due = int(r[3] or 0)
        req_on = int(r[4] or 0)
        com_due = int(r[5] or 0)
        com_on = int(r[6] or 0)
        rows.append({
            "supplierId": str(r[0] or ""),
            "supplierName": str(r[1] or r[0] or ""),
            "totalOrders": int(r[2] or 0),
            "requestedDue": req_due,
            "requestedOnTime": req_on,
            "requestedOnTimePct": round(100.0 * req_on / req_due, 2) if req_due else 0.0,
            "committedDue": com_due,
            "committedOnTime": com_on,
            "committedOnTimePct": round(100.0 * com_on / com_due, 2) if com_due else 0.0,
            "lateOrders": int(r[7] or 0),
            "incompleteOrders": int(r[8] or 0),
            "openRiskValue": round(float(r[9] or 0), 2),
            "totalOrderValue": round(float(r[10] or 0), 2),
            "avgDaysLate": round(float(r[11] or 0), 1),
        })
    return json.dumps(rows)
}

ClassMethod PurchaseOrders() As %String [ Language = python ]
{
    import json
    import iris

    sql = (
        "SELECT purchaseOrderId, supplierId, supplierName, snapshotDate, "
        "requestedDue, requestedOnTime, committedDue, committedOnTime, "
        "requestedBucket, committedBucket, orderValue, openRiskValue, daysLate, completedDate "
        "FROM Giftline.SupplierFact ORDER BY openRiskValue DESC, purchaseOrderId"
    )
    rows = []
    for r in iris.sql.exec(sql):
        rows.append({
            "purchaseOrderId": str(r[0] or ""),
            "supplierId": str(r[1] or ""),
            "supplierName": str(r[2] or ""),
            "snapshotDate": str(r[3] or ""),
            "requestedDue": int(r[4] or 0),
            "requestedOnTime": int(r[5] or 0),
            "committedDue": int(r[6] or 0),
            "committedOnTime": int(r[7] or 0),
            "requestedBucket": str(r[8] or ""),
            "committedBucket": str(r[9] or ""),
            "orderValue": round(float(r[10] or 0), 2),
            "openRiskValue": round(float(r[11] or 0), 2),
            "daysLate": round(float(r[12] or 0), 1),
            "completedDate": str(r[13] or ""),
        })
    return json.dumps(rows)
}

ClassMethod SwapProposals() As %String [ Language = python ]
{
    import json
    import iris

    sql = (
        "SELECT SnapshotDate, Product, ProductName, SwapText, Lines, Baskets, "
        "Revenue, CliffUnitsUsed, FirstShip, Lots "
        "FROM Giftline.SwapProposal ORDER BY Revenue DESC"
    )
    rows = []
    for r in iris.sql.exec(sql):
        rows.append({
            "snapshotDate": str(r[0] or ""),
            "product": str(r[1] or ""),
            "productName": str(r[2] or ""),
            "swapText": str(r[3] or ""),
            "lines": int(r[4] or 0),
            "baskets": round(float(r[5] or 0), 2),
            "revenue": round(float(r[6] or 0), 2),
            "cliffUnitsUsed": round(float(r[7] or 0), 2),
            "firstShip": str(r[8] or ""),
            "lots": str(r[9] or ""),
        })
    return json.dumps(rows)
}

ClassMethod InventoryExpiry(asOf As %String = "2026-12-11") As %String [ Language = python ]
{
    import datetime
    import json
    import iris

    ref = datetime.date.fromisoformat(asOf)
    products = {str(r[0]): (str(r[1] or r[0]), str(r[2] or "")) for r in iris.sql.exec("SELECT uid, name, productCategory FROM SC_Data.Product")}
    sql = (
        "SELECT uid, siteLocationId, productId, quantity, quantityUom, CAST(expirationDate AS VARCHAR(19)) "
        "FROM SC_Data.ProductInventory WHERE quantity>0 ORDER BY expirationDate, uid"
    )
    rows = []
    for r in iris.sql.exec(sql):
        exp_raw = str(r[5] or "")
        if len(exp_raw) < 10:
            continue
        exp_day = datetime.date.fromisoformat(exp_raw[:10])
        days = (exp_day - ref).days
        bucket = "expired" if days < 0 else "within21Days" if days <= 21 else "days22To45" if days <= 45 else "healthy"
        sku = str(r[2] or "")
        name, cat = products.get(sku, (sku, ""))
        rows.append({
            "snapshotDate": asOf,
            "lotId": str(r[0] or ""),
            "locationId": str(r[1] or ""),
            "productId": sku,
            "productName": name,
            "category": cat,
            "quantity": round(float(r[3] or 0), 2),
            "unit": str(r[4] or ""),
            "expirationDate": exp_day.isoformat(),
            "daysToExpiry": days,
            "expiryBucket": bucket,
        })
    return json.dumps(rows)
}

ClassMethod Humidity() As %String [ Language = python ]
{
    import json
    import iris

    sql = (
        "SELECT LocationId, CAST(StartsAt AS VARCHAR(19)), RelativeHumidity, InDampRun, Source "
        "FROM Giftline_Humidity.Reading WHERE IsCurrent=1 ORDER BY StartsAt"
    )
    rows = []
    for r in iris.sql.exec(sql):
        rows.append({
            "locationId": str(r[0] or ""),
            "startsAt": str(r[1] or ""),
            "relativeHumidity": round(float(r[2] or 0), 1),
            "inDampRun": int(r[3] or 0),
            "source": str(r[4] or ""),
        })
    return json.dumps(rows)
}

}
