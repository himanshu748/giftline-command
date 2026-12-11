# Giftline's own dataset: basket substitution rules

`basket-substitutions.csv` is written in the same column layout as the official
`BOM.csv`, so the installer loads it into the native `SC_Data.BOM` table next to
the contest recipes. Every row is an alternate component (`Is Alternate = YES`):

- `ProductId` is the gift basket,
- `SubstituteFor` is the ingredient it replaces,
- `ItemId` and `Quantity` are what goes into one basket instead of the whole
  quantity of the replaced ingredient.

The rules were written for CrunchCo's three short ingredients in the Dec 11
snapshot and keep each basket's theme: gingerbread cookies swap for butter sugar
cookies or shortbread, dark chocolate Santas for milk chocolate truffles, and
candy canes for peppermint bark. Swap Desk only proposes a swap when the
substitute can be packed with lots that stay sellable for 21 days after the
order's committed ship date.
