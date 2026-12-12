Class Giftline.SupplierCube Extends %DeepSee.CubeDefinition [ DependsOn = Giftline.SupplierFact ]
{

XData Cube [ XMLNamespace = "http://www.intersystems.com/deepsee" ]
{
<cube xmlns="http://www.intersystems.com/deepsee" name="GiftlineSupplierPerformance" displayName="Giftline Supplier Performance" sourceClass="Giftline.SupplierFact">
  <dimension name="Supplier">
    <hierarchy name="H1">
      <level name="SupplierId" sourceProperty="SupplierId"/>
    </hierarchy>
  </dimension>
  <dimension name="RequestedBucket">
    <hierarchy name="H1">
      <level name="RequestedBucket" sourceProperty="RequestedBucket"/>
    </hierarchy>
  </dimension>
  <dimension name="CommittedBucket">
    <hierarchy name="H1">
      <level name="CommittedBucket" sourceProperty="CommittedBucket"/>
    </hierarchy>
  </dimension>
  <measure name="RequestedDue" sourceProperty="RequestedDue" aggregate="SUM"/>
  <measure name="RequestedOnTime" sourceProperty="RequestedOnTime" aggregate="SUM"/>
  <measure name="CommittedDue" sourceProperty="CommittedDue" aggregate="SUM"/>
  <measure name="CommittedOnTime" sourceProperty="CommittedOnTime" aggregate="SUM"/>
  <measure name="OrderValue" sourceProperty="OrderValue" aggregate="SUM"/>
  <measure name="OpenRiskValue" sourceProperty="OpenRiskValue" aggregate="SUM"/>
  <measure name="DaysLate" sourceProperty="DaysLate" aggregate="AVG"/>
  <calculatedMember name="RequestedOnTimePct" dimension="MEASURES" valueExpression="(100.0 * [Measures].[RequestedOnTime]) / [Measures].[RequestedDue]" formatString="0.00"/>
  <calculatedMember name="CommittedOnTimePct" dimension="MEASURES" valueExpression="(100.0 * [Measures].[CommittedOnTime]) / [Measures].[CommittedDue]" formatString="0.00"/>
</cube>
}

}
