/// Data Integration entry point: polls the weather source on a schedule (CallInterval, default hourly)
/// and hands each poll to Giftline.Humidity.Operation inside SCO's interoperability production.
Class Giftline.Humidity.Service Extends Ens.BusinessService
{

Parameter ADAPTER = "Ens.InboundAdapter";

Parameter SETTINGS = "LocationId:Basic,Latitude:Basic,Longitude:Basic,TargetConfigName:Basic:selector?context={Ens.ContextSearch/ProductionItems?targets=1&productionName=@productionId}";

Property LocationId As %String(MAXLEN = 64) [ InitialExpression = "LOC-WARE-001" ];

Property Latitude As %Numeric(SCALE = 4) [ InitialExpression = 40.2641 ];

Property Longitude As %Numeric(SCALE = 4) [ InitialExpression = -76.7954 ];

Property TargetConfigName As %String(MAXLEN = 128) [ InitialExpression = "Giftline Humidity Ingest" ];

Method OnProcessInput(pInput As %RegisteredObject, Output pOutput As %RegisteredObject) As %Status
{
    Set request=##class(Giftline.Humidity.PollRequest).%New()
    Set request.LocationId=..LocationId,request.Latitude=..Latitude,request.Longitude=..Longitude
    Quit ..SendRequestSync(..TargetConfigName,request,.pOutput,300)
}

}
