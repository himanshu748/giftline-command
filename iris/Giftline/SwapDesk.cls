/// Swap Desk inside IRIS. The planner is the same pure-Python module the control tower
/// uses (installed as giftline_swap_desk in <install>/mgr/python); this class runs it
/// with Embedded Python straight against the SC_Data tables, the supplier fact table and
/// Giftline's own swap guardrails (Giftline.SwapRecipe),
/// then stores the proposals in Giftline.SwapProposal for the native dashboard.
Class Giftline.SwapDesk Extends %RegisteredObject
{

/// Plan the snapshot with and without swaps and return the result as JSON.
/// The installer persists proposals; read-only REST callers pass persist=0.
ClassMethod Run(asOf As %String = "2026-12-11", persist As %Boolean = 1) As %String [ Language = python ]
{
    import datetime
    import json
    import iris
    import giftline_swap_desk as desk

    def rows(sql, names):
        return [dict(zip(names, row)) for row in iris.sql.exec(sql)]

    as_of = datetime.date.fromisoformat(asOf)
    products = {r["uid"]: r for r in rows("SELECT uid,name FROM SC_Data.Product", ["uid", "name"])}
    result = desk.compare(
        bom=rows("SELECT uid,productId,itemId,quantity,isAlternate,substituteFor FROM SC_Data.BOM",
                 ["uid", "productid", "itemid", "quantity", "isalternate", "substitutefor"]),
        inventory=rows("SELECT uid,productId,quantity,expirationDate FROM SC_Data.ProductInventory WHERE quantity>0",
                       ["uid", "productid", "quantity", "expirationdate"]),
        open_sales=rows("SELECT o.uid,o.customerId,o.requestedShipDate,o.committedShipDate,l.uid,l.productId,l.quantity,l.value "
                        "FROM SC_Data.SalesOrder o JOIN SC_Data.SalesOrderLine l ON l.salesOrderId=o.uid WHERE o.orderStatus='Open'",
                        ["orderid", "customerid", "requestedshipdate", "committedshipdate", "lineid", "productid", "quantity", "value"]),
        open_purchase=rows("SELECT po.uid,po.supplierId,po.requestedDeliveryDate,pol.uid,pol.productId,pol.quantity "
                           "FROM SC_Data.PurchaseOrder po JOIN SC_Data.PurchaseOrderLine pol ON pol.purchaseOrderId=po.uid WHERE po.orderStatus='Open'",
                           ["orderid", "supplierid", "requesteddeliverydate", "lineid", "productid", "quantity"]),
        facts=rows("SELECT supplierId,daysLate,requestedBucket FROM Giftline.SupplierFact", ["supplierid", "dayslate", "requestedbucket"]),
        products=products,
        demand_plan=rows("SELECT productId,startDate,timeFrameDays,quantity FROM SC_Data.DemandPlan",
                         ["productid", "startdate", "timeframedays", "quantity"]),
        guardrails=rows("SELECT RecipeId,SignOff,LabelChange,StoreNote FROM Giftline.SwapRecipe",
                        ["recipeid", "signoff", "labelchange", "storenote"]),
        as_of=as_of,
    )

    if persist:
        if list(iris.sql.exec("SELECT COUNT(*) FROM Giftline.SwapProposal"))[0][0]:
            # DELETE on an empty table reports SQLCODE 100, which Embedded Python raises.
            iris.sql.exec("DELETE FROM Giftline.SwapProposal")
        insert = ("INSERT INTO Giftline.SwapProposal (SnapshotDate,Product,ProductName,SwapText,Lines,Baskets,Revenue,CliffUnitsUsed,FirstShip,Lots,SignOff,LabelChange,StoreNote) "
                  "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)")
        for card in result["cards"]:
            text = "; ".join(f"{s['withName']} x{s['unitsPerBasket']:g} for {s['replaceName']}" for s in card["swaps"])
            lots = ", ".join(f"{lot['lotId']} ({lot['expiresAt']})" for lot in card["lots"])
            iris.sql.exec(insert, asOf, card["product"], card["productName"], text, card["lines"], card["baskets"],
                          card["revenue"], card["cliffUnitsUsed"], card["firstShip"], lots[:1000],
                          card["signOff"], 1 if card["labelChange"] else 0,
                          " ".join(dict.fromkeys(s["storeNote"] for s in card["swaps"]))[:500])

    body = {"asOf": asOf, "engine": "Embedded Python in IRIS", "summary": result["summary"],
            "comparison": result["comparison"], "cards": result["cards"], "rules": result["rules"],
            "supplierSlipDays": result["supplierSlipDays"]}
    text = json.dumps(body)
    if persist:
        iris.gref("^Giftline")["swapDesk"] = json.dumps({"asOf": asOf, "comparison": result["comparison"]})
    return text
}

}
