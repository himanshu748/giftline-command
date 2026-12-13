/// Builds Sam's native IRIS BI dashboard ("Giftline/Sam Monday Morning") on the SCO cubes,
/// the Giftline supplier and humidity cubes and the Swap Desk KPI. Safe to run again: it replaces its own items.
Class Giftline.Dashboard Extends %RegisteredObject
{

Parameter FOLDER = "Giftline";

Parameter DASHBOARD = "Sam Monday Morning";

/// SCO ships /csp/sc with Analytics (DeepSee) switched off, which makes the user portal answer
/// "Forbidden". Switch it on so the dashboard opens in the browser.
ClassMethod EnableAnalytics(app As %String = "/csp/sc") As %Status
{
    New $Namespace
    Set $Namespace="%SYS"
    Set sc=##class(Security.Applications).Get(app,.props)
    Quit:$$$ISERR(sc) sc
    Quit:+$get(props("DeepSeeEnabled")) $$$OK
    Kill props
    Set props("DeepSeeEnabled")=1
    Quit ##class(Security.Applications).Modify(app,.props)
}

ClassMethod Install() As %Status
{
    Set sc=$$$OK
    Try {
        $$$ThrowOnError(..EnableAnalytics())
        Set pivots=$ListBuild(
            $ListBuild("Supplier on-time","GiftlineSupplierPerformance","SELECT {[Measures].[RequestedOnTimePct],[Measures].[CommittedOnTimePct]} ON 0, ORDER([Supplier].[H1].[SupplierId].Members,[Measures].[RequestedOnTimePct],BASC) ON 1 FROM [GiftlineSupplierPerformance]"),
            $ListBuild("Inventory by expiration status","ProductInventoryCube","SELECT [Measures].[totalQuantity] ON 0, [expirationStatus].Members ON 1 FROM [ProductInventoryCube]"),
            $ListBuild("Open orders vs committed ship date","SalesOrderCube","SELECT {[Measures].[%COUNT],[Measures].[totalOrderValue]} ON 0, [latestShipVsCommitted].Members ON 1 FROM [SalesOrderCube] %FILTER [orderStatus].&[Open]"),
            $ListBuild("Revenue by basket","SalesOrderLineCube","SELECT {[Measures].[lineValue],[Measures].[quantity]} ON 0, NON EMPTY ORDER([productCategory].[H1].[productName].Members,[Measures].[lineValue],BDESC) ON 1 FROM [SalesOrderLineCube]"),
            $ListBuild("Warehouse humidity ahead","GiftlineWarehouseHumidity","SELECT {[Measures].[DampHours],[Measures].[PeakHumidity],[Measures].[AverageHumidity]} ON 0, [Location].[H1].[LocationId].Members ON 1 FROM [GiftlineWarehouseHumidity]")
        )
        For i=1:1:$ListLength(pivots) {
            Set spec=$List(pivots,i)
            Set full=..#FOLDER_"/"_$List(spec,1)_".pivot"
            If ##class(%DeepSee.UserLibrary.Utils).%FolderItemExists(full) {
                $$$ThrowOnError(##class(%DeepSee.UserLibrary.Utils).%DeleteFolderItem(full))
            }
            Set pivot=##class(%DeepSee.Dashboard.Pivot).%New()
            Set pivot.folderName=..#FOLDER, pivot.name=$List(spec,1), pivot.cubeName=$List(spec,2)
            Set pivot.mdx=$List(spec,3), pivot.userMDX=$List(spec,3), pivot.manualMode=1, pivot.autoExecute=1, pivot.public=1
            $$$ThrowOnError(pivot.%Save())
        }

        Set full=..#FOLDER_"/"_..#DASHBOARD_".dashboard"
        If ##class(%DeepSee.UserLibrary.Utils).%FolderItemExists(full) {
            $$$ThrowOnError(##class(%DeepSee.UserLibrary.Utils).%DeleteFolderItem(full))
        }
        Set dash=##class(%DeepSee.Dashboard.Definition).%New()
        Set dash.folderName=..#FOLDER, dash.name=..#DASHBOARD, dash.public=1
        Set dash.title="CrunchCo: Sam's Monday morning (snapshot 11 Dec 2026)"
        Set dash.snapTo=1, dash.snapGrid=1, dash.gridCols=12, dash.gridRows=16

        // name, title, data source, subtype, row, col, rowSpan, colSpan
        Set widgets=$ListBuild(
            $ListBuild("swap","Swap Desk: recipe changes that pack short baskets","GiftlineSwapDesk.kpi","pivot",0,0,4,12),
            $ListBuild("supplier","Supplier on-time % (requested and committed dates)",..#FOLDER_"/Supplier on-time.pivot","barChart",4,0,4,6),
            $ListBuild("expiry","Inventory units by expiration status",..#FOLDER_"/Inventory by expiration status.pivot","pieChart",4,6,4,6),
            $ListBuild("late","Open store orders vs committed ship date",..#FOLDER_"/Open orders vs committed ship date.pivot","pivot",8,0,4,5),
            $ListBuild("revenue","Revenue by gift basket",..#FOLDER_"/Revenue by basket.pivot","barChart",8,5,4,7),
            $ListBuild("humidity","Outdoor humidity ahead (NWS feed, GiftlineDampHoursAhead KPI)",..#FOLDER_"/Warehouse humidity ahead.pivot","pivot",12,0,4,12)
        )
        For i=1:1:$ListLength(widgets) {
            Set spec=$List(widgets,i)
            Set w=##class(%DeepSee.Dashboard.Widget).%New()
            Set w.name=$List(spec,1), w.title=$List(spec,2), w.dataSource=$List(spec,3)
            Set w.type="pivot", w.subtype=$List(spec,4)
            Set w.homeRowL=$List(spec,5), w.homeColL=$List(spec,6), w.rowSpanL=$List(spec,7), w.colSpanL=$List(spec,8)
            Set w.showToolbar=1
            Do dash.widgets.Insert(w)
        }
        $$$ThrowOnError(dash.%Save())
    } Catch ex {
        Set sc=ex.AsStatus()
    }
    Quit sc
}

}
