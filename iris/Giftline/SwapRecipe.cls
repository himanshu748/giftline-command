/// Giftline's own dataset: one guardrail row per alternate basket recipe (data/swap-guardrails.csv).
/// SC_Data.BOM says which swaps are allowed; this table adds what SCO has no column for:
/// who signs the swap off, whether the basket's contents card must be reprinted and the note
/// Sam sends to stores. Giftline.SwapDesk reads it with Embedded Python and puts these columns
/// on every proposal; a recipe without a row here always goes to the buyer.
Class Giftline.SwapRecipe Extends %Persistent
{

/// SC_Data.BOM uid of the alternate recipe row, e.g. SWAP-006.
Property RecipeId As %String(MAXLEN = 64) [ Required ];

/// auto = Sam and the packing lead approve it; buyer = the buyer signs off first.
Property SignOff As %String(DISPLAYLIST = ",Auto,Buyer", VALUELIST = ",auto,buyer") [ InitialExpression = "buyer", Required ];

/// The basket's printed contents card has to change.
Property LabelChange As %Boolean [ InitialExpression = 0 ];

/// What stores are told about the substitute item.
Property StoreNote As %String(MAXLEN = 500);

Index RecipeIdx On RecipeId [ Unique ];

/// Replace the table with the rows of the guardrail CSV. Default: the copy IPM installs next to the Swap Desk module.
ClassMethod Load(path As %String = "") As %Integer [ Language = python ]
{
    import csv
    import os
    import iris

    if not path:
        path = os.path.join(iris.cls("%SYSTEM.Util").ManagerDirectory(), "python", "giftline_swap_guardrails.csv")
    if list(iris.sql.exec("SELECT COUNT(*) FROM Giftline.SwapRecipe"))[0][0]:
        # DELETE on an empty table reports SQLCODE 100, which Embedded Python raises.
        iris.sql.exec("DELETE FROM Giftline.SwapRecipe")
    insert = "INSERT INTO Giftline.SwapRecipe (RecipeId,SignOff,LabelChange,StoreNote) VALUES (?,?,?,?)"
    count = 0
    with open(path, newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            sign_off = (row.get("signOff") or "buyer").strip().lower()
            label = 1 if (row.get("labelChange") or "").strip().upper() in ("Y", "YES", "1", "TRUE") else 0
            iris.sql.exec(insert, row["recipeId"].strip(), sign_off if sign_off in ("auto", "buyer") else "buyer", label, row.get("storeNote") or "")
            count += 1
    return count
}

/// IPM Activate step: load the shipped guardrails.
ClassMethod LoadDefaults() As %Status
{
    try {
        set count=..Load()
        write "Giftline swap guardrails loaded: ",count,!
    } catch ex {
        return ex.AsStatus()
    }
    return $$$OK
}

}
