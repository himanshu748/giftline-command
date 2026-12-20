Include %occStatus

/// Small public REST surface for the Giftline Command demo.
Class Giftline.REST Extends %CSP.REST
{

Parameter UseSession = 0;

XData UrlMap [ XMLNamespace = "http://www.intersystems.com/urlmap" ]
{
<Routes>
    <Route Url="/health" Method="GET" Call="Health"/>
    <Route Url="/docs" Method="GET" Call="Docs"/>
    <Route Url="/openapi.json" Method="GET" Call="OpenAPI"/>
    <Route Url="/next-lot" Method="GET" Call="NextLot"/>
    <Route Url="/supplier-facts" Method="GET" Call="SupplierFacts"/>
    <Route Url="/swap-desk" Method="GET" Call="SwapDesk"/>
    <Route Url="/bi/suppliers" Method="GET" Call="BISuppliers"/>
    <Route Url="/bi/purchase-orders" Method="GET" Call="BIPurchaseOrders"/>
    <Route Url="/bi/swap-desk" Method="GET" Call="BISwapDesk"/>
    <Route Url="/bi/inventory-expiry" Method="GET" Call="BIInventoryExpiry"/>
    <Route Url="/bi/humidity" Method="GET" Call="BIHumidity"/>
</Routes>
}

/// Create the /giftline web application. Run once in SC as an administrator.
ClassMethod Install() As %Status
{
    If $Namespace'="SC" Quit $$$ERROR($$$GeneralError,"Install from the SC namespace")
    New $Namespace
    Set $Namespace="%SYS"
    Set path="/giftline"
    If ##class(Security.Applications).Exists(path) Quit $$$OK
    Set properties("NameSpace")="SC"
    Set properties("DispatchClass")="Giftline.REST"
    Set properties("Description")="Giftline Command inventory and supplier API"
    Set properties("AutheEnabled")=32
    Set properties("Enabled")=1
    Quit ##class(Security.Applications).Create(path,.properties)
}

/// Service health probe.
/// @summary Check Giftline REST API health
/// @tag System
ClassMethod Health() As %Status
{
    Set body=##class(%DynamicObject).%New()
    Do body.%Set("ok",1,"boolean")
    Do body.%Set("service","giftline-command","string")
    Quit ..Send("200 OK",body)
}

/// Serve the auto-generated interactive API documentation UI (Community Opportunity DPI-I-767).
/// @summary Interactive OpenAPI documentation UI (DPI-I-767)
/// @tag AutoDocs (DPI-I-767)
ClassMethod Docs() As %Status
{
    Set %response.Status="200 OK"
    Set %response.ContentType="text/html; charset=utf-8"
    Write ##class(Giftline.AutoDocs).RenderUI("/giftline/openapi.json","Giftline Command - Interactive API Docs")
    Quit $$$OK
}

/// Dynamically introspect any compiled %CSP.REST dispatch class into an OpenAPI 3.0.3 schema (DPI-I-767).
/// @summary Live OpenAPI 3.0.3 specification from %CSP.REST UrlMap
/// @tag AutoDocs (DPI-I-767)
/// @param class optional default=Giftline.REST Compiled %CSP.REST class to introspect
ClassMethod OpenAPI() As %Status
{
    Set cls=..Param("class")
    If cls="" Set cls="Giftline.REST"
    If '..CleanClass(cls) Quit ..SendError("400 Bad Request","invalid_parameters","class must be a valid IRIS class name")
    Set json=##class(Giftline.AutoDocs).OpenAPISpec(cls,"/giftline")
    Quit ..SendRawJSON(json)
}

/// Return the earliest-expiring lot that can still ship after the sellable window.
/// The window defaults to 21 days (the contest's "within the next 3 weeks" rule) and can be
/// changed per call with minDays=0..365. A lot expiring exactly on asOf + minDays is too soon.
/// @summary FEFO next-expiring eligible inventory lot
/// @tag Warehouse Operations
/// @param sku required default=PART002 Product SKU ID
/// @param location required default=LOC-WARE-001 Warehouse site location ID
/// @param asOf required default=2026-12-11 Snapshot reference date (YYYY-MM-DD)
/// @param minDays optional default=21 Minimum sellable days remaining after asOf (0..365)
ClassMethod NextLot() As %Status
{
    Set sku=..Param("sku")
    Set location=..Param("location")
    Set asOf=..Param("asOf")
    Set minDays=..Param("minDays")
    If minDays="" Set minDays=21
    If '(..CleanId(sku)&&..CleanId(location)&&..DateOnly(asOf)) {
        Quit ..SendError("400 Bad Request","invalid_parameters","sku, location and asOf=YYYY-MM-DD are required")
    }
    If (minDays'?1.3N)||(minDays>365) {
        Quit ..SendError("400 Bad Request","invalid_parameters","minDays must be a whole number from 0 to 365")
    }
    Set minDays=+minDays
    Set day=$ZDateH(asOf,3)
    Set cutoff=$ZDate(day+minDays+1,3)_" 00:00:00"
    Set sql="SELECT TOP 1 uid,CAST(expirationDate AS VARCHAR(19)),quantity,quantityUom FROM SC_Data.ProductInventory WHERE productId=? AND siteLocationId=? AND quantity>0 AND expirationDate>=CAST(? AS TIMESTAMP) ORDER BY expirationDate,uid"
    Set statement=##class(%SQL.Statement).%New()
    If $$$ISERR(statement.%Prepare(sql)) Quit ..SendError("500 Internal Server Error","inventory_query_failed","Inventory query could not be prepared")
    Set result=statement.%Execute(sku,location,cutoff)
    If '$IsObject(result) Quit ..SendError("500 Internal Server Error","inventory_query_failed","Inventory query returned no result")
    If 'result.%Next() Quit ..SendError("404 Not Found","no_eligible_lot","No in-stock lot remains sellable beyond the requested window")
    If (result.%SQLCODE'=0)&(result.%SQLCODE'=100) Quit ..SendError("500 Internal Server Error","inventory_query_failed","Inventory query failed")

    Set body=##class(%DynamicObject).%New()
    Do body.%Set("sku",sku,"string")
    Do body.%Set("location",location,"string")
    Do body.%Set("asOf",asOf,"string")
    Do body.%Set("lotId",result.%GetData(1),"string")
    Do body.%Set("expiresAt",result.%GetData(2),"string")
    Do body.%Set("quantity",result.%GetData(3),"number")
    Do body.%Set("unit",result.%GetData(4),"string")
    Do body.%Set("minDays",minDays,"number")
    Do body.%Set("rule","FEFO: positive stock, unexpired, and sellable beyond asOf + "_minDays_" days","string")
    Quit ..Send("200 OK",body)
}

/// Run Swap Desk inside IRIS (Embedded Python) and return the plan with and without swaps.
/// @summary Run Swap Desk planner in Embedded Python
/// @tag Warehouse Operations
/// @param asOf optional default=2026-12-11 Snapshot reference date (YYYY-MM-DD)
ClassMethod SwapDesk() As %Status
{
    Set asOf=..Param("asOf")
    If asOf="" Set asOf="2026-12-11"
    If '..DateOnly(asOf) Quit ..SendError("400 Bad Request","invalid_parameters","asOf must be YYYY-MM-DD")
    Try {
        Set json=##class(Giftline.SwapDesk).Run(asOf,0)
    } Catch ex {
        Quit
    }
    If $Get(json)="" Quit ..SendError("500 Internal Server Error","swap_desk_failed","Swap Desk could not run inside IRIS")
    Quit ..SendRawJSON(json)
}

/// Read back the top 100 scored supplier facts used by the native cube.
/// @summary Top 100 scored supplier purchase-order facts
/// @tag Warehouse Operations
ClassMethod SupplierFacts() As %Status
{
    Set rows=##class(%DynamicArray).%New()
    Set sql="SELECT TOP 100 purchaseOrderId,supplierId,supplierName,requestedBucket,committedBucket,orderValue,openRiskValue,daysLate,completedDate FROM Giftline.SupplierFact ORDER BY openRiskValue DESC"
    Set statement=##class(%SQL.Statement).%New()
    If $$$ISERR(statement.%Prepare(sql)) Quit ..SendError("500 Internal Server Error","fact_query_failed","Supplier fact query could not be prepared")
    Set result=statement.%Execute()
    If '$IsObject(result) Quit ..SendError("500 Internal Server Error","fact_query_failed","Supplier fact query returned no result")
    While result.%Next() {
        Set row=##class(%DynamicObject).%New()
        Do row.%Set("purchaseOrderId",result.%GetData(1),"string")
        Do row.%Set("supplierId",result.%GetData(2),"string")
        Do row.%Set("supplierName",result.%GetData(3),"string")
        Do row.%Set("requestedBucket",result.%GetData(4),"string")
        Do row.%Set("committedBucket",result.%GetData(5),"string")
        Do row.%Set("orderValue",result.%GetData(6),"number")
        Do row.%Set("openRiskValue",result.%GetData(7),"number")
        Do row.%Set("daysLate",result.%GetData(8),"number")
        Do row.%Set("completedDate",result.%GetData(9),"string")
        Do rows.%Push(row)
    }
    Set body=##class(%DynamicObject).%New()
    Do body.%Set("rows",rows)
    Do body.%Set("rowCount",rows.%Size(),"number")
    Quit ..Send("200 OK",body)
}

/// Tabular supplier reliability summary for Power BI / Tableau.
/// @summary BI table: Supplier OTIF & open risk
/// @tag Power BI Data Feeds
ClassMethod BISuppliers() As %Status
{
    Quit ..SendRawJSON(##class(Giftline.BI).Suppliers())
}

/// Complete scored purchase-order fact table for Power BI / Tableau.
/// @summary BI table: All scored purchase orders
/// @tag Power BI Data Feeds
ClassMethod BIPurchaseOrders() As %Status
{
    Quit ..SendRawJSON(##class(Giftline.BI).PurchaseOrders())
}

/// Swap Desk alternate-recipe proposals for Power BI / Tableau.
/// @summary BI table: Swap Desk recipe proposals
/// @tag Power BI Data Feeds
ClassMethod BISwapDesk() As %Status
{
    Quit ..SendRawJSON(##class(Giftline.BI).SwapProposals())
}

/// Positive-stock inventory lots with FEFO expiry buckets for Power BI / Tableau.
/// @summary BI table: Inventory lots & expiry buckets
/// @tag Power BI Data Feeds
/// @param asOf optional default=2026-12-11 Snapshot reference date (YYYY-MM-DD)
ClassMethod BIInventoryExpiry() As %Status
{
    Set asOf=..Param("asOf")
    If asOf="" Set asOf="2026-12-11"
    If '..DateOnly(asOf) Quit ..SendError("400 Bad Request","invalid_parameters","asOf must be YYYY-MM-DD")
    Quit ..SendRawJSON(##class(Giftline.BI).InventoryExpiry(asOf))
}

/// Current hourly warehouse humidity readings for Power BI / Tableau.
/// @summary BI table: Warehouse hourly humidity forecast
/// @tag Power BI Data Feeds
ClassMethod BIHumidity() As %Status
{
    Quit ..SendRawJSON(##class(Giftline.BI).Humidity())
}

ClassMethod Param(name As %String) As %String [ Private ]
{
    If $Data(%request.Data(name,2)) Quit ""
    Quit $Get(%request.Data(name,1))
}

ClassMethod CleanId(value As %String) As %Boolean [ Private ]
{
    If ($Length(value)<1)!($Length(value)>128) Quit 0
    Quit value?1(1AN,1"-",1"_",1".",1" ")0.127(1AN,1"-",1"_",1".",1" ")
}

ClassMethod CleanClass(value As %String) As %Boolean [ Private ]
{
    If ($Length(value)<1)!($Length(value)>128) Quit 0
    Quit value?1(1A,1"%")0.127(1AN,1".")
}

ClassMethod DateOnly(value As %String) As %Boolean [ Private ]
{
    If value'?4N1"-"2N1"-"2N Quit 0
    Quit ($ZDate($ZDateH(value,3),3)=value)
}

ClassMethod SendError(httpStatus As %String, code As %String, message As %String) As %Status [ Private ]
{
    Set body=##class(%DynamicObject).%New()
    Do body.%Set("error",code,"string")
    Do body.%Set("message",message,"string")
    Quit ..Send(httpStatus,body)
}

ClassMethod Send(httpStatus As %String, body As %DynamicObject) As %Status [ Private ]
{
    Set %response.Status=httpStatus
    Set %response.ContentType="application/json"
    Write body.%ToJSON()
    Quit $$$OK
}

ClassMethod SendRawJSON(json As %String) As %Status [ Private ]
{
    Set %response.Status="200 OK"
    Set %response.ContentType="application/json"
    Write json
    Quit $$$OK
}

}
