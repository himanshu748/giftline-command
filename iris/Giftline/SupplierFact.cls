Include %occStatus

/// One scored purchase-order fact for the Holiday Rush supplier cube.
Class Giftline.SupplierFact Extends %Persistent
{

Property SnapshotDate As %String(MAXLEN = 10) [ Required ];

Property PurchaseOrderId As %String(MAXLEN = 128) [ Required ];

Property SupplierId As %String(MAXLEN = 128) [ Required ];

Property SupplierName As %String(MAXLEN = 160);

Property RequestedDue As %Integer(MINVAL = 0, MAXVAL = 1) [ Required ];

Property RequestedOnTime As %Integer(MINVAL = 0, MAXVAL = 1) [ Required ];

Property CommittedDue As %Integer(MINVAL = 0, MAXVAL = 1) [ Required ];

Property CommittedOnTime As %Integer(MINVAL = 0, MAXVAL = 1) [ Required ];

Property RequestedBucket As %String(MAXLEN = 24) [ Required ];

Property CommittedBucket As %String(MAXLEN = 24) [ Required ];

Property OrderValue As %Numeric(SCALE = 2);

Property OpenRiskValue As %Numeric(SCALE = 2);

Property DaysLate As %Numeric(SCALE = 1);

Property CompletedDate As %String(MAXLEN = 10);

Index OneRowPerOrder On PurchaseOrderId [ Unique ];

/// Remove all rows in the current snapshot staging table.
ClassMethod Clear() As %Status
{
    Set statement=##class(%SQL.Statement).%New()
    Set sc=statement.%Prepare("DELETE FROM Giftline.SupplierFact")
    If $$$ISERR(sc) Quit sc
    Set result=statement.%Execute()
    If '$IsObject(result) Quit $$$ERROR($$$GeneralError,"Supplier fact clear returned no result")
    Set code=result.%SQLCODE
    If (code'=0)&(code'=100) Quit $$$ERROR($$$GeneralError,"Supplier fact clear failed with SQLCODE "_code)
    Quit $$$OK
}

}
