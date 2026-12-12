/// One hourly outdoor relative-humidity forecast reading for a warehouse location,
/// ingested by the Giftline humidity feed (Giftline.Humidity.Service -> Giftline.Humidity.Operation).
Class Giftline.Humidity.Reading Extends %Persistent
{

Property LocationId As %String(MAXLEN = 64) [ Required ];

/// Forecast hour start, UTC, ODBC format
Property StartsAt As %TimeStamp [ Required ];

Property RelativeHumidity As %Numeric(MAXVAL = 100, MINVAL = 0, SCALE = 1) [ Required ];

/// 1 when this hour sits in a run of at least two consecutive hours at or above the threshold
Property InDampRun As %Boolean [ InitialExpression = 0 ];

/// 1 for readings from the latest ingest of this location; older forecasts are kept as history
Property IsCurrent As %Boolean [ InitialExpression = 1 ];

/// "nws-live" or "nws-archive"
Property Source As %String(MAXLEN = 32);

Property FeedUrl As %String(MAXLEN = 300);

Property ProviderUpdatedAt As %String(MAXLEN = 40);

Property IngestedAt As %TimeStamp;

Property BatchId As %String(MAXLEN = 64);

/// SCO's KPI issue engine names each issue after the uid of the record it flags. Every damp hour of one
/// warehouse shares the warehouse's uid, so SCO keeps one humidity issue per warehouse, impacting that Location.
Property uid As %String(MAXLEN = 64) [ SqlComputeCode = {set {*}={LocationId}}, SqlComputed, SqlComputeOnChange = LocationId ];

Index LocationHour On (LocationId, StartsAt, BatchId) [ Unique ];

Index CurrentIdx On (LocationId, IsCurrent);

Storage Default
{
<Data name="ReadingDefaultData">
<Value name="1">
<Value>%%CLASSNAME</Value>
</Value>
<Value name="2">
<Value>LocationId</Value>
</Value>
<Value name="3">
<Value>StartsAt</Value>
</Value>
<Value name="4">
<Value>RelativeHumidity</Value>
</Value>
<Value name="5">
<Value>InDampRun</Value>
</Value>
<Value name="6">
<Value>IsCurrent</Value>
</Value>
<Value name="7">
<Value>Source</Value>
</Value>
<Value name="8">
<Value>FeedUrl</Value>
</Value>
<Value name="9">
<Value>ProviderUpdatedAt</Value>
</Value>
<Value name="10">
<Value>IngestedAt</Value>
</Value>
<Value name="11">
<Value>BatchId</Value>
</Value>
<Value name="12">
<Value>uid</Value>
</Value>
</Data>
<DataLocation>^Giftline.Humidity.ReadingD</DataLocation>
<DefaultData>ReadingDefaultData</DefaultData>
<IdLocation>^Giftline.Humidity.ReadingD</IdLocation>
<IndexLocation>^Giftline.Humidity.ReadingI</IndexLocation>
<StreamLocation>^Giftline.Humidity.ReadingS</StreamLocation>
<Type>%Storage.Persistent</Type>
}

}
