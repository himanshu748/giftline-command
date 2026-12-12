# Demo video script (under 5 minutes)

The story is one Monday morning for Sam, the CrunchCo planner. Record the screen with the installer already finished.

## 0:00 to 0:30 · The question

Say: "It's Monday, Dec 11. Late suppliers have left some gift baskets short. Sam needs to know what to fix first, before the holiday rush."

Show the control tower at http://127.0.0.1:8080 and read the top answer out loud.

## 0:30 to 1:30 · The action queue

Walk down the queue in order: humidity protection first, then the Swap Desk change with the most revenue behind it, then blocked ingredients, missing supplier commitments, FEFO rotation and supplier review. Say one line on why each sits where it does.

## 1:30 to 2:45 · Swap Desk, the twist

Open the Swap Desk panel.

- Every open store order can be packed. The forecast can't.
- Approving the swaps protects about $90,845 of forecast revenue and 8,036 fewer units age out unsold.
- Point at the top row: which basket, which recipe change, how many baskets it packs and which soon-to-expire lots it uses.

Say: "The alternate recipes come from the BOM table. Swap Desk only uses stock we have to spare, and picks the lots closest to expiring."

## 2:45 to 3:30 · Native SCO

Open the native dashboard "Giftline/Sam Monday Morning" in the SCO user portal. Show the Swap Desk KPI widget, supplier on-time %, inventory by expiration status and late open orders.

Then run in a terminal:

```bash
set -a; . ./.env; set +a
curl -s -u "$GIFTLINE_IRIS_USER:$GIFTLINE_IRIS_PASSWORD" 'http://127.0.0.1:52773/giftline/swap-desk?asOf=2026-12-11' | python3 -m json.tool | head -20
```

Say: "This is the same planner running inside IRIS with Embedded Python, in about a third of a second."

## 3:30 to 4:15 · The four contest tasks

- FEFO lot picker with PART002: show the 21-day rule, then try minDays=14.
- Supplier performance: Golden Oven Bakery and Prairie Crunch Snacks.
- Humidity: open Interoperability > Production in the SC namespace, show Giftline Humidity Feed and its message trace, then the WarehouseHumidity issue it raised from the GiftlineDampHoursAhead KPI.

## 4:15 to 4:45 · Close

Say: "One command installs it on the SCO image from a clean clone. Every number you saw comes from the official contest data." Show the repo README and its bonus table.
