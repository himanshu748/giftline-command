/// Ingests a warehouse humidity forecast, refreshes the GiftlineWarehouseHumidity cube, reads the
/// GiftlineDampHoursAhead Business KPI and opens or closes the warehouse's SCO humidity issue to match.
Class Giftline.Humidity.Operation Extends Ens.BusinessOperation
{

Parameter INVOCATION = "Queue";

Parameter SETTINGS = "ArchiveFile:Basic,ThresholdPct:Basic,UseLiveFeed:Basic,KpiName:Basic";

/// Archived NWS forecast used when the live service can't be reached
Property ArchiveFile As %String(MAXLEN = 300) [ InitialExpression = "/usr/irissys/mgr/python/giftline_nws_archive.json" ];

Property ThresholdPct As %Numeric [ InitialExpression = 80 ];

Property UseLiveFeed As %Boolean [ InitialExpression = 1 ];

Property KpiName As %String [ InitialExpression = "GiftlineDampHoursAhead" ];

Method OnMessage(pRequest As Giftline.Humidity.PollRequest, Output pResponse As Giftline.Humidity.PollResponse) As %Status
{
    Set sc=..Poll(pRequest.LocationId,pRequest.Latitude,pRequest.Longitude,..ArchiveFile,..ThresholdPct,..UseLiveFeed,.result)
    Quit:$$$ISERR(sc) sc
    Set pResponse=##class(Giftline.Humidity.PollResponse).%New()
    Set pResponse.Source=result.source,pResponse.HoursIngested=result.hoursIngested,pResponse.DampHours=result.dampHours
    Set pResponse.PeakHumidity=result.peakHumidity,pResponse.FirstDampHour=result.firstDampHour
    Set pResponse.KpiValue=result.kpi.value,pResponse.IssueAction=result.kpi.issue,pResponse.IssueUid=result.kpi.issueUid
    If result.liveError'="" $$$LOGWARNING("Live NWS feed unavailable, used archive: "_result.liveError)
    Quit $$$OK
}

/// The whole pipeline in one call, so the installer and the production run the same code.
ClassMethod Poll(locationId As %String, latitude As %Numeric, longitude As %Numeric, archiveFile As %String, threshold As %Numeric = 80, live As %Boolean = 1, Output result As %DynamicObject, kpiName As %String = "GiftlineDampHoursAhead") As %Status
{
    Set result="",sc=$$$OK
    Try {
        Set result={}.%FromJSON(##class(Giftline.Humidity.Feed).Ingest(locationId,latitude,longitude,archiveFile,threshold,live))
        $$$ThrowOnError(##class(%DeepSee.Utils).%BuildCube("GiftlineWarehouseHumidity",0,0))
        Set result.kpi=..EvaluateKpi(kpiName,locationId,result)
    } Catch ex {
        Set sc=ex.AsStatus()
    }
    Quit sc
}

/// Evaluate the GiftlineDampHoursAhead Business KPI (its SCO definition gives the cube, measure and thresholds) and keep one SCO issue per warehouse in step
/// with it: open (or refresh) the issue when the KPI reaches its warningThreshold, close it when it drops back.
ClassMethod EvaluateKpi(kpiName As %String, locationId As %String, result As %DynamicObject) As %DynamicObject
{
    Set def=##class(SC.Core.API.KPI.KpiApiImpl).GetKpiDefinitionByName(kpiName)
    If '$isobject(def) Throw ##class(%Exception.General).%New("KPI "_kpiName_" is not registered")
    Set warning=def.warningThreshold,watching=def.watchingThreshold
    // The KPI's own cube and measure, sliced to this warehouse on the KPI's Location dimension
    Set spec=def.deepseeKpiSpec,level=spec.kpiDimensions.GetAt(1).cubeDimension
    Set mdx="SELECT [Measures].["_spec.kpiMeasure_"] ON 0 FROM ["_spec.cube_"] %FILTER "_level_".&["_locationId_"]"
    Set rs=##class(%DeepSee.ResultSet).%New()
    $$$ThrowOnError(rs.%PrepareMDX(mdx))
    $$$ThrowOnError(rs.%Execute())
    Set value=+rs.%GetOrdinalValue(1)
    Set state=$select(value>=warning:"warning",value>=watching:"watching",1:"ok")
    Set id=""
    &sql(SELECT TOP 1 ID INTO :id FROM SC_Data.Issue WHERE impactedObjectId = :locationId AND status = 'open' AND (triggerObjectId = :kpiName OR issueCategory = 'WarehouseHumidity') ORDER BY ID DESC)
    Set open=$select(SQLCODE=0:##class(SC.Data.Issue).%OpenId(id),1:"")
    Set action="none",rolled=""
    If $isobject(open),state="warning" {
        // A new damp spell after the one this issue describes has already passed: close the old issue, open a new one
        Set old=$select(open.issueData'="":{}.%FromJSON(open.issueData),1:{})
        Set oldEnd=$select($isobject(old.window):old.window.%Get(1),1:"")
        Set newStart=result.firstDampWindow.window.%Get(0)
        Set now=$zdatetime($ztimestamp,3,1)
        If oldEnd'="",$translate($extract(oldEnd,1,19),"T"," ")']now,$extract(oldEnd,1,19)'=$extract(newStart,1,19),$extract(newStart,1,19)]$extract(oldEnd,1,19) {
            Set open.status="closed",open.closeTime=now,open.resolutionType="noLongerValid"
            Set open.resolutionNote="That damp spell has passed; a new one starts "_newStart
            $$$ThrowOnError(open.%Save())
            Set rolled=open.uid,open=""
        }
    }
    If state="warning" {
        Set window=result.firstDampWindow
        If '$isobject(open) {
            Set uid="GL-HUM-"_locationId_"-"_$translate($extract(window.window.%Get(0),1,16),"-:","")_"Z",oldId=""
            &sql(SELECT ID INTO :oldId FROM SC_Data.Issue WHERE uid = :uid)
            If SQLCODE=0 {
                // The same damp window came back after the issue was closed: reopen it
                Set open=##class(SC.Data.Issue).%OpenId(oldId)
                Set open.closeTime="",open.resolutionType="",open.resolutionNote=""
            } Else {
                Set open=##class(SC.Data.Issue).%New(),open.uid=uid
            }
            Set open.status="open",open.triggerType="KPI",open.triggerObjectId=kpiName
            Set open.impactedObjectType="Location",open.impactedObjectId=locationId
            Set open.issueCategory="WarehouseHumidity",open.source="NWS",open.severity=def.defaultIssueSeverity,open.urgency=2
            Set action=$select(oldId'="":"reopened",1:"opened")
        } Else {
            Set action="refreshed",open.triggerType="KPI",open.triggerObjectId=kpiName
        }
        Set evidence={"kpi":(kpiName),"kpiValue":(value),"warningThreshold":(warning),"window":(window.window),"hourlyOutdoorRelativeHumidityPct":(window.hourlyOutdoorRelativeHumidityPct),"peakOutdoorRelativeHumidityPct":(window.peakOutdoorRelativeHumidityPct),"thresholdPct":(result.thresholdPct),"weatherSource":(result.feedUrl),"feed":(result.source),"providerUpdatedAt":(result.providerUpdatedAt),"readingScope":"Outdoor forecast; protective action required before indoor exposure"}
        Set open.description="High outdoor humidity forecast for "_locationId_": "_value_" damp hours ahead, peak "_window.peakOutdoorRelativeHumidityPct_"%"
        Set open.issueData=evidence.%ToJSON()
        $$$ThrowOnError(open.%Save())
    } ElseIf $isobject(open) {
        Set open.status="closed",open.closeTime=$zdatetime($ztimestamp,3,1)
        Set open.resolutionType="noLongerValid",open.resolutionNote="Damp hours ahead fell to "_value_", under the KPI warning threshold of "_warning
        $$$ThrowOnError(open.%Save())
        Set action="closed"
    }
    Quit {"kpi":(kpiName),"value":(value),"watchingThreshold":(watching),"warningThreshold":(warning),"state":(state),"issue":(action),"issueUid":($select($isobject(open):open.uid,1:"")),"closedPastSpell":(rolled)}
}

}
