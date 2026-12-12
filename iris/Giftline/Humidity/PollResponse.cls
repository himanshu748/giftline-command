/// What one humidity ingest found.
Class Giftline.Humidity.PollResponse Extends Ens.Response
{

Property Source As %String(MAXLEN = 32);

Property HoursIngested As %Integer;

Property DampHours As %Integer;

Property PeakHumidity As %Numeric(SCALE = 1);

Property FirstDampHour As %String(MAXLEN = 40);

Property KpiValue As %Numeric;

/// opened, refreshed, closed or none
Property IssueAction As %String;

Property IssueUid As %String(MAXLEN = 100);

Storage Default
{
<Data name="PollResponseDefaultData">
<Subscript>"PollResponse"</Subscript>
<Value name="1">
<Value>Source</Value>
</Value>
<Value name="2">
<Value>HoursIngested</Value>
</Value>
<Value name="3">
<Value>DampHours</Value>
</Value>
<Value name="4">
<Value>PeakHumidity</Value>
</Value>
<Value name="5">
<Value>FirstDampHour</Value>
</Value>
<Value name="6">
<Value>KpiValue</Value>
</Value>
<Value name="7">
<Value>IssueAction</Value>
</Value>
<Value name="8">
<Value>IssueUid</Value>
</Value>
</Data>
<DefaultData>PollResponseDefaultData</DefaultData>
<Type>%Storage.Persistent</Type>
}

}
