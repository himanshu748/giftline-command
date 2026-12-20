/// One Swap Desk recipe change, written by Giftline.SwapDesk (Embedded Python) for the
/// native dashboard and the /giftline/swap-desk REST endpoint.
Class Giftline.SwapProposal Extends %Persistent
{

Property SnapshotDate As %String;

Property Product As %String(MAXLEN = 64);

Property ProductName As %String(MAXLEN = 200);

/// Human-readable change, e.g. "Milk Chocolate Truffles (12 ct) x1 for Dark Chocolate Santas".
Property SwapText As %String(MAXLEN = 500);

Property Lines As %Integer;

Property Baskets As %Numeric(SCALE = 2);

Property Revenue As %Numeric(SCALE = 2);

Property CliffUnitsUsed As %Numeric(SCALE = 2);

Property FirstShip As %String;

/// Soonest-expiring substitute lots this swap draws, comma separated.
Property Lots As %String(MAXLEN = 1000);

/// From Giftline.SwapRecipe: auto or buyer (buyer if any swap in the card needs the buyer).
Property SignOff As %String;

/// From Giftline.SwapRecipe: the basket's contents card has to be reprinted.
Property LabelChange As %Boolean;

/// From Giftline.SwapRecipe: the note Sam sends to stores.
Property StoreNote As %String(MAXLEN = 500);

Index SnapshotIdx On SnapshotDate;

}
