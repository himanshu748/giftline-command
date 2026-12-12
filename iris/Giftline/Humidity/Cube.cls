/// Analytics cube over the latest humidity forecast per warehouse location.
Class Giftline.Humidity.Cube Extends %DeepSee.CubeDefinition [ DependsOn = Giftline.Humidity.Reading ]
{

XData Cube [ XMLNamespace = "http://www.intersystems.com/deepsee" ]
{
<cube name="GiftlineWarehouseHumidity" displayName="Giftline warehouse humidity" sourceClass="Giftline.Humidity.Reading" buildRestriction="IsCurrent=1" defaultListing="Readings">
  <dimension name="Location" hasAll="false">
    <hierarchy name="H1">
      <level name="LocationId" sourceProperty="LocationId"/>
    </hierarchy>
  </dimension>
  <dimension name="Damp" hasAll="false">
    <hierarchy name="H1">
      <level name="InDampRun" sourceProperty="InDampRun"/>
    </hierarchy>
  </dimension>
  <measure name="DampHours" displayName="Damp hours ahead" sourceProperty="InDampRun" aggregate="SUM" type="integer"/>
  <measure name="PeakHumidity" displayName="Peak relative humidity %" sourceProperty="RelativeHumidity" aggregate="MAX" type="number"/>
  <measure name="AverageHumidity" displayName="Average relative humidity %" sourceProperty="RelativeHumidity" aggregate="AVG" type="number"/>
  <listing name="Readings" fieldList="uid,LocationId,StartsAt,RelativeHumidity,InDampRun,Source"/>
</cube>
}

}
