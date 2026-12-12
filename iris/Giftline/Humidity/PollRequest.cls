/// Ask the humidity operation to fetch and ingest the hourly forecast for one warehouse.
Class Giftline.Humidity.PollRequest Extends Ens.Request
{

Property LocationId As %String(MAXLEN = 64);

Property Latitude As %Numeric(SCALE = 4);

Property Longitude As %Numeric(SCALE = 4);

Storage Default
{
<Data name="PollRequestDefaultData">
<Subscript>"PollRequest"</Subscript>
<Value name="1">
<Value>LocationId</Value>
</Value>
<Value name="2">
<Value>Latitude</Value>
</Value>
<Value name="3">
<Value>Longitude</Value>
</Value>
</Data>
<DefaultData>PollRequestDefaultData</DefaultData>
<Type>%Storage.Persistent</Type>
}

}
