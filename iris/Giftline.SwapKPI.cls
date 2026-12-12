/// Native BI KPI over the Swap Desk proposals that Giftline.SwapDesk stores.
Class Giftline.SwapKPI Extends %DeepSee.KPI
{

XData KPI [ XMLNamespace = "http://www.intersystems.com/deepsee/kpi" ]
{
<kpi xmlns="http://www.intersystems.com/deepsee/kpi" name="GiftlineSwapDesk" displayName="Giftline Swap Desk" sourceType="sql"
 sql="SELECT ProductName||': '||SwapText AS Swap, Lines, Baskets, Revenue, CliffUnitsUsed, FirstShip FROM Giftline.SwapProposal ORDER BY Revenue DESC">
<property name="Lines" displayName="Order lines" columnNo="2"/>
<property name="Baskets" displayName="Baskets" columnNo="3"/>
<property name="Revenue" displayName="Revenue" columnNo="4" format="$#,#"/>
<property name="CliffUnitsUsed" displayName="Near-expiry units used" columnNo="5"/>
<property name="FirstShip" displayName="First pack" columnNo="6"/>
</kpi>
}

}
