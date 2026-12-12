/// Adds the humidity feed to SCO's running interoperability production (SC.Core.BP.SCDefaultProduction):
/// "Giftline Humidity Feed" (business service, polls hourly) -> "Giftline Humidity Ingest" (business operation).
Class Giftline.Humidity.Setup Extends %RegisteredObject
{

Parameter PRODUCTION = "SC.Core.BP.SCDefaultProduction";

Parameter SERVICE = "Giftline Humidity Feed";

Parameter OPERATION = "Giftline Humidity Ingest";

/// Build the (empty) humidity cube so the Business KPI can be registered before the first poll.
ClassMethod PrepareCube() As %Status
{
    Quit ##class(%DeepSee.Utils).%BuildCube("GiftlineWarehouseHumidity",0,0)
}

ClassMethod Install(locationId As %String = "LOC-WARE-001", latitude As %Numeric = 40.2641, longitude As %Numeric = -76.7954, pollSeconds As %Integer = 3600) As %Status
{
    Set sc=$$$OK
    Try {
        Set production=##class(Ens.Config.Production).%OpenId(..#PRODUCTION,,.sc)
        $$$ThrowOnError(sc)
        For name=..#SERVICE,..#OPERATION {
            Set item=production.FindItemByConfigName(name)
            If $isobject(item) Do production.RemoveItem(item)
        }
        Set operation=##class(Ens.Config.Item).%New()
        Set operation.Name=..#OPERATION,operation.ClassName="Giftline.Humidity.Operation",operation.PoolSize=1,operation.Enabled=1
        Set operation.Comment="Giftline: stores NWS humidity readings, rebuilds GiftlineWarehouseHumidity and keeps the SCO humidity issue in step with the GiftlineDampHoursAhead KPI"
        Do ..Setting(operation,"Host","ArchiveFile",$system.Util.ManagerDirectory()_"python/giftline_nws_archive.json")
        Do production.Items.Insert(operation)
        Set service=##class(Ens.Config.Item).%New()
        Set service.Name=..#SERVICE,service.ClassName="Giftline.Humidity.Service",service.PoolSize=1,service.Enabled=1
        Set service.Comment="Giftline: polls the National Weather Service hourly forecast for the warehouse"
        Do ..Setting(service,"Host","LocationId",locationId)
        Do ..Setting(service,"Host","Latitude",latitude)
        Do ..Setting(service,"Host","Longitude",longitude)
        Do ..Setting(service,"Host","TargetConfigName",..#OPERATION)
        Do ..Setting(service,"Adapter","CallInterval",pollSeconds)
        Do production.Items.Insert(service)
        $$$ThrowOnError(production.%Save())
        $$$ThrowOnError(production.SaveToClass())
        $$$ThrowOnError(##class(Ens.Director).UpdateProduction(60))
    } Catch ex {
        Set sc=ex.AsStatus()
    }
    Quit sc
}

ClassMethod Setting(item As Ens.Config.Item, target As %String, name As %String, value As %String) [ Private ]
{
    Set setting=##class(Ens.Config.Setting).%New()
    Set setting.Target=target,setting.Name=name,setting.Value=value
    Do item.Settings.Insert(setting)
}

/// Latest poll the production made, for the installer's proof.
ClassMethod LastPoll() As %String
{
    Set id="",body=""
    &sql(SELECT TOP 1 MessageBodyId INTO :id FROM Ens.MessageHeader WHERE MessageBodyClassName = 'Giftline.Humidity.PollResponse' ORDER BY ID DESC)
    Quit:SQLCODE'=0 ""
    Set response=##class(Giftline.Humidity.PollResponse).%OpenId(id)
    Quit:'$isobject(response) ""
    Quit {"source":(response.Source),"hoursIngested":(response.HoursIngested),"dampHours":(response.DampHours),"peakHumidity":(response.PeakHumidity),"kpiValue":(response.KpiValue),"issue":(response.IssueAction),"issueUid":(response.IssueUid)}.%ToJSON()
}

}
