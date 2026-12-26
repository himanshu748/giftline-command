# Giftline Command: Holiday Rush Control Tower

**TL;DR:** On the official Dec 11 data, CrunchCo comes up 4,500 gift baskets short of its forecast while good stock in the same warehouse gets too old to ship. **Swap Desk** uses the second problem to fix the first. It repacks short baskets with alternate recipes and takes the lots that will expire soonest. That makes **$90,845** more forecast revenue packable, cuts the shortage to 3,007 baskets and leaves **8,036** fewer units to age out. All 812 open store order lines can still be packed.

Giftline Command puts that decision in Sam's Monday queue, next to the late suppliers, the expiring lots and the humidity alert. It runs on InterSystems Supply Chain Orchestrator (SCO) and covers all four contest tasks.

**[Open the live demo](https://giftline-command.developer.iris-cloud.app/)** (no login, read-only, so click anything) · [Watch the video](https://himanshu748.github.io/giftline-command/giftline-demo.mp4) (3 min 41 sec, captioned) · [Read the Swap Desk code](https://github.com/himanshu748/giftline-command/blob/main/service/swap_desk.py) · [Try the API](https://giftline-command.developer.iris-cloud.app/api/docs)

![Giftline Command dashboard](docs/dashboard.png)

## Try it in two minutes

1. Open the [live demo](https://giftline-command.developer.iris-cloud.app/) and find **What if a recipe change is declined?** SWAP-006 is already selected. Declining it leaves 895 more baskets short and $56,136.05 less to pack.
2. Now pick **SWAP-002**. Declining this one leaves 3 more baskets short but makes $3,690.03 more packable, because baskets share the same stock. That is why Sam sees the effect of each swap before saying yes.
3. Scroll to **Swap Desk**. Four of the eight swaps are marked AUTO and four wait for the BUYER. Each one has the note to send to stores.
4. In the **FEFO lot picker**, change **As of** from December 11 to December 14 and press **Find next lot**. The answer moves from the lot expiring January 2 to the one expiring January 9, because the first is now inside the 21-day no-ship window.

## What is interesting technically

- **The planner runs inside IRIS.** `Giftline.SwapDesk` is Embedded Python. It reads orders, lots, purchase orders and alternate recipes from `SC_Data` and plans the warehouse lot by lot.
- **The $90,845 is a net figure.** The whole plan runs twice, with and without swaps. A swap that takes stock from a later basket counts against the total.
- **Late suppliers are part of the plan.** Open purchase orders arrive at their requested date plus that supplier's own 80th percentile delay.

## The four contest tasks

| Contest task | In Giftline Command |
| --- | --- |
| Supplier on-time KPI | DeepSee cube and native Business KPIs: 1,006 of 1,267 due orders arrived on time and in full by the requested date (79.40%) |
| Next-expiring lot API | `GET /giftline/next-lot`, an IRIS REST route that skips expired lots and anything inside 21 days |
| Humidity alerts | An hourly National Weather Service feed in the SCO production drives a Business KPI, which opens and closes a `WarehouseHumidity` issue in SCO |
| Warehouse dashboard | The control tower above plus a [native SCO dashboard](#native-sco-dashboard) with six widgets |

## The six decisions in the queue

Giftline Command brings six warehouse decisions into one prioritized action queue.

1. **Supplier reliability:** requested-date and committed-date on-time performance, late/incomplete orders, and open purchase value at risk.
2. **Inventory expiry:** FEFO pressure split into expired, inside the 21-day no-ship window, 22–45 days, and healthy stock.
3. **Revenue unblock:** BOM explosion across open gift-basket sales orders, so planners see which missing ingredient blocks the most revenue.
4. **Inbound execution risk:** open purchase lines with no registered shipment movement are escalated before they become late receipts.
5. **Weather/product exposure:** consecutive high outdoor humidity hours create a native SCO issue and quantify soft goods at risk.
6. **Swap Desk:** short baskets are repacked with alternate recipes from `SC_Data.BOM`, using stock that would otherwise age out (details below).

Every action includes an owner, impact, evidence, and concrete next step.

## Swap Desk: the late supplier and the expiring stock are one problem

Sam's late-supplier problem and expiring-stock problem pull in opposite directions: some ingredients are short because a supplier is late, while others sit in the warehouse until they cross the three-week no-ship line. In the Dec 11 snapshot that is literal. Candy canes, gingerbread cookies and dark chocolate Santas are short, while thousands of milk chocolate truffles, shortbread tins and peppermint bark expire in the next 22 to 45 days.

Swap Desk (`service/swap_desk.py`) plans the warehouse lot by lot:

1. **Promises first.** All open store order lines are planned in committed-ship-date order, then the demand plan (forecast net of orders already placed), spread day by day in packs of 10 baskets.
2. **Real lots, real rule.** Each ingredient is drawn FEFO from actual lots, and a lot only counts if it stays sellable 21 days after that line's ship date. Open purchase orders arrive on their requested date plus that supplier's own 80th percentile slip, computed from the supplier fact table.
3. **Swap only from surplus.** When a line is short, Swap Desk tries the alternate recipes in `SC_Data.BOM` (`isAlternate = 1`, `substituteFor`). It only takes substitute stock that no later basket needs for its own recipe, and among valid swaps it prefers the one that uses the soonest-expiring lots.
4. **Honest net effect.** The whole plan runs twice, with and without swaps, and the dashboard shows the difference, not the sum of individual swaps.

Results on the official snapshot (reproduced by `python3 -m unittest discover -s verification`):

| Measure | Without swaps | With Swap Desk |
|---|---|---|
| Open store order lines packable | 812 of 812 | 812 of 812 |
| Forecast baskets that cannot be packed | 4,500 | 3,007 |
| Forecast revenue left unpacked | $244,100 | $153,255 |
| Sellable units that age out unused | 41,348 | 33,312 |

The swap rules are Giftline's own dataset: [`data/basket-substitutions.csv`](data/basket-substitutions.csv), 10 rows in the official `BOM.csv` layout that the installer loads into `SC_Data.BOM` next to the contest recipes. Each rule keeps the basket's theme (gingerbread cookies to butter sugar cookies or shortbread, dark chocolate Santas to milk chocolate truffles, candy canes to peppermint bark).

SCO has no place to say who may approve a swap, so Giftline adds its own table for it: [`data/swap-guardrails.csv`](data/swap-guardrails.csv) is loaded into the new IRIS table `Giftline.SwapRecipe` (one row per alternate recipe, new columns `signOff`, `labelChange` and `storeNote`). Swap Desk reads it with Embedded Python and puts the columns on every proposal: four of the eight swaps are auto-approved, four (the Office Party tray and the premium Winter Wonderland basket) wait for the buyer, and one needs a new contents card. The action queue routes buyer swaps to the buyer, the control tower shows the sign-off and the note Sam sends to stores, and a recipe without a guardrail row always goes to the buyer.

`GET /api/promise?runs=40` adds a Monte Carlo view on top: each run draws every open purchase order's lateness from its supplier's history (orders never fully received count as 14 days late) and reports the chance each line can be packed on time, before and after swaps. The seed is fixed, so the numbers are repeatable.

## Architecture

```text
Official Holiday Rush CSVs
        │
        ▼
install.py ──► SC_Data tables in SCO/IRIS
        │
        ├──► Giftline.SupplierFact (one scored fact per purchase order)
        │         └──► GiftlineSupplierPerformance DeepSee cube
        │                    └──► native SCO Business KPIs
        │
        ├──► Giftline.REST /giftline/next-lot
        │         └──► FEFO API: skips expired and ≤21-day lots
        │
        ├──► SCO production: Giftline Humidity Feed ──► Giftline Humidity Ingest
        │         └──► GiftlineWarehouseHumidity cube ──► GiftlineDampHoursAhead KPI
        │                    └──► WarehouseHumidity issue in SCO Issue Management
        │
        └──► control_tower.py + static UI
                  └──► Monday action queue at http://127.0.0.1:8080
```

The control tower is intentionally thin: native SCO/IRIS objects own the durable evidence, while the Python service joins the signals and presents decisions. It uses only Python's standard library and the already-pulled SCO container image as its runtime, so there is no second application image to build or download.

## Prerequisites

- Docker with the Compose plugin (`docker compose version`)
- Python 3.10+
- Ability to pull `containers.intersystems.com/intersystems/supplychainorchestrator-community:2026.1-1.7.3`
- About 4 GB free memory for the local demo
- Internet access on first install to download the official contest dataset (17 CSVs from a pinned commit of `isc-chlangle/sc-developer-contest-setup`, SHA-256 checked) and for the optional live weather lookup; without weather access, the installer automatically replays the bundled NWS archive

## Install and run

From a fresh clone:

```bash
git clone https://github.com/himanshu748/giftline-command.git
cd giftline-command
python3 -m install
```

The installer is destructive only to the two local demo containers named `giftline-sco` and `giftline-control`. It:

1. creates a random local service password in `.env` if one does not exist;
2. starts SCO Community Edition;
3. downloads the official CrunchCo CSVs into `dataset/` (pinned commit, checksums verified, skipped when already present) and loads all 17 into native `SC_Data` tables;
4. verifies row counts;
5. installs IPM 0.10.11 from the InterSystems package registry (checksum verified) and loads Giftline as the `giftline-command` IPM module: the IRIS classes, the `/giftline` REST app and the Swap Desk planner in IRIS's Embedded Python path;
6. computes supplier facts and builds the cube;
7. runs Swap Desk inside IRIS with Embedded Python and builds the native SCO dashboard;
8. creates a dedicated local demo service user;
9. registers the Business KPIs;
10. adds the humidity feed to SCO's interoperability production and waits for its first poll to open the humidity issue;
11. verifies the FEFO and Swap Desk REST APIs; and
12. starts the control tower.

Expected time is roughly 3–6 minutes, dominated by the first image pull and IRIS startup.

Last verified on Dec 13, 2026 from a clean clone on Linux (Docker 29, SCO Community `2026.1-1.7.3`) with `dataset/` deleted beforehand: `fetch_dataset.py` downloaded and SHA-256-verified all 17 official CSVs from `isc-chlangle/sc-developer-contest-setup@0d839e1`, `install.py` installed IPM `0.10.11` and loaded `giftline-command` via `zpm "load"`, all 4 native Business KPIs registered and returned values, `/giftline/next-lot` and `/giftline/swap-desk` returned the exact figures above (`$90,845.07` protected, `8,036` fewer aged-out units), `/giftline/openapi.json` (OpenAPI 3.0.3, 11 routes) and `/giftline/docs` passed (`DPI-I-767`), all 5 `/giftline/bi/*` Power BI feeds matched their TMDL schemas, the native SCO dashboard built with its 6 widgets, and the SCO interoperability humidity feed polled live `api.weather.gov` (156 hours, 58 damp hours, peak 96%) and opened `WarehouseHumidity` issue `GL-HUM-LOC-WARE-001-20261213T1100Z`.

Open:

- **Control tower (start here):** <http://127.0.0.1:8080>, no login
- **Interactive API docs (DPI-I-767):** <http://127.0.0.1:8080/api/docs>, no login. "Try it" runs each read-only route through the control tower (`/api/iris/*`). The OpenAPI 3.0.3 JSON is at `/api/openapi.json`.
- **IRIS REST root:** <http://127.0.0.1:52773/giftline> (HTTP basic auth, see below)
- **Native SCO dashboard:** <http://127.0.0.1:52773/csp/sc/_DeepSee.UserPortal.DashboardViewer.zen?DASHBOARD=Giftline/Sam%20Monday%20Morning.dashboard>
- **Management portal:** <http://127.0.0.1:52773/csp/sys/%25CSP.Portal.Home.zen?$NAMESPACE=SC>
- **Power BI Desktop project:** [`bi/powerbi/GiftlineCommand.pbip`](bi/powerbi/GiftlineCommand.pbip) (instructions in [`bi/README.md`](bi/README.md))

**Signing in to IRIS.** The native dashboard, the Management Portal and the direct `/giftline` REST calls ask for an IRIS login. Use user `giftline` and the `GIFTLINE_IRIS_PASSWORD` value that the installer wrote to `.env` (`cat .env`). The installer prints these links and the user name when it finishes.

The local Docker Compose services bind to loopback (`127.0.0.1`) only; the separate Developer Cloud demo is publicly accessible without a login.

## Demo flow for judges

In **What if a recipe change is declined?**, select SWAP-006. Without the truffle substitution, another 895 forecast baskets stay unpacked and packable value falls by $56,136.05. Now select SWAP-002. Withholding that shortbread substitution leaves three more forecast baskets short but increases packable value by $3,690.03. All 812 store lines still fit in both scenarios.

The control tower reruns the same Python planner once per alternate BOM row, removing only that permission. Each result compares with the full plan. The other panels keep the full plan so Sam can compare against it. Results can overlap because recipes share stock. The public replay stores all ten outcomes from SCO.

1. Start at the control tower.
2. Read the top answer: the first thing Sam should do.
3. Compare the action queue priorities:
   - humidity protection;
   - the Swap Desk recipe change with the most revenue behind it;
   - ingredient unblocking by revenue exposure;
   - missing supplier shipment commitments;
   - FEFO rotation;
   - supplier review.
4. Open the **Swap Desk** panel: store orders are all packable, the forecast is not, and the table shows which swap to approve first, how many baskets it packs and which soon-to-expire lots it uses.
5. Use the **FEFO lot picker** with the prefilled `PART002`, `LOC-WARE-001`, `2026-12-11` values. It calls the native IRIS REST class and returns a positive-stock lot expiring after `asOf + 21 days`.
6. Scroll to supplier performance. Golden Oven Bakery and Prairie Crunch Snacks stand out as unreliable on requested dates while still carrying substantial open purchase value.
7. Inspect the native proof panel for the cube, KPI names, REST endpoint, and issue category.
8. Optional: open the Management Portal and query the objects directly.

There is also a [static Monday snapshot](https://himanshu748.github.io/giftline-command/), a read-only replay of the Dec 11 data. It was captured before the buyer sign-off guardrails were added, so use the live demo or a fresh local install for the current version.

### Useful verification commands

**Machine-readable control-tower report**

```bash
curl -s http://127.0.0.1:8080/api/monday | python3 -m json.tool
```

**Dashboard-proxied native FEFO lookup**

```bash
curl -s 'http://127.0.0.1:8080/api/next-lot?sku=PART002&location=LOC-WARE-001&asOf=2026-12-11' | python3 -m json.tool
```

**Swap Desk numbers, same JSON the dashboard uses**

```bash
curl -s http://127.0.0.1:8080/api/monday | python3 -c "import json,sys; print(json.dumps(json.load(sys.stdin)['swapDesk']['comparison'], indent=2))"
```

**Swap Desk computed inside IRIS by Embedded Python (run `set -a; . ./.env; set +a` first)**

```bash
curl -s -u "$GIFTLINE_IRIS_USER:$GIFTLINE_IRIS_PASSWORD" 'http://127.0.0.1:52773/giftline/swap-desk?asOf=2026-12-11' | python3 -m json.tool | head -30
```

**Monte Carlo promise confidence (takes a few seconds)**

```bash
curl -s 'http://127.0.0.1:8080/api/promise?runs=40' | python3 -m json.tool | head -40
```

**Offline deterministic tests (download the official CSVs on first run, no IRIS needed)**

```bash
python3 -m unittest discover -s verification -v
```

**Installer's machine-readable proof**

```bash
cat verification/install-summary.json
```

## Native InterSystems implementation

### DeepSee cube and supplier performance KPI

`iris/Giftline/SupplierFact.cls` stores one scored fact per purchase order. `service/supplier_scoring.py` performs receipt matching at the order-line level: an order is complete only when every positive-quantity line is fully received. Requested and committed delivery performance are calculated separately.

`iris/Giftline/SupplierCube.cls` exposes those facts as the `GiftlineSupplierPerformance` cube with supplier and bucket dimensions plus order-count, value-at-risk, and lateness measures. The installer builds the cube and registers three native Business KPIs:

- `GiftlineRequestedOnTimePercent`
- `GiftlineCommittedOnTimePercent`
- `GiftlineOpenSupplierRiskValue`

The deterministic baseline for the official snapshot is:

- requested-date cohort: **1,006 on-time of 1,267 due orders** (`79.40%` aggregate KPI value)
- committed-date cohort: **672 on-time of 1,277 due orders** (`52.62%` aggregate KPI value)
- open supplier value at risk: **$2,151,392.50**

The installer does not merely create the KPI definitions: it calls the SCO KPI value endpoint for each one and fails installation if a value cannot be read back.

### FEFO inventory REST API

`iris/Giftline/REST.cls` installs `/giftline` as an IRIS REST application. Its key endpoint is:

```text
GET /giftline/next-lot?sku=PART002&location=LOC-WARE-001&asOf=2026-12-11
```

It validates inputs, queries positive inventory by expiration date, skips expired lots, and skips anything expiring within the next 21 days. A lot that expires exactly on day 21 counts as too soon. The window is a parameter: add `minDays=14` (0 to 365) to try a different shipping horizon. This makes the warehouse rule executable instead of merely descriptive.

### Humidity alerts: Data Integration, Business KPI and Issue Management

The humidity feed runs inside SCO's own interoperability production, `SC.Core.BP.SCDefaultProduction`, which the installer extends with two items:

1. **Giftline Humidity Feed** (`iris/Giftline/Humidity/Service.cls`), a business service that polls every hour (`CallInterval`, 3600 seconds) for warehouse `LOC-WARE-001` at 40.2641, -76.7954.
2. **Giftline Humidity Ingest** (`iris/Giftline/Humidity/Operation.cls`), a business operation that:
   - fetches the National Weather Service hourly forecast with Embedded Python (`Feed.cls`) and stores every hour in `Giftline.Humidity.Reading`, flagging hours that sit in a run of **two or more consecutive hours at or above 80% relative humidity**;
   - rebuilds the `GiftlineWarehouseHumidity` cube (damp hours, peak and average humidity by location);
   - evaluates the `GiftlineDampHoursAhead` Business KPI from its SCO definition (cube, measure, watching threshold 1, warning threshold 2);
   - opens a `WarehouseHumidity` issue in SCO Issue Management when the KPI reaches its warning threshold, refreshes it while the damp spell lasts and closes it (`noLongerValid`) when the forecast dries out. The issue carries `triggerType` KPI, the KPI name, the first damp window, the hourly readings, the peak and the weather source.

With live weather the issue depends on the real forecast, so a dry week opens nothing. A new damp spell after the one an open issue describes has passed closes that issue and opens a fresh one. For a repeatable demo, set `UseLiveFeed` to 0 on the **Giftline Humidity Ingest** item in the production. If the weather service can't be reached, the operation replays `service/nws-hourly-archive.json`, a real NWS response for the warehouse captured on Dec 9, 2026, and logs a warning in the production's event log. Every poll shows up in the production's message trace as a `Giftline.Humidity.PollRequest` and `PollResponse`. The installer waits for the first poll and puts its result in `verification/install-summary.json`.

`service/humidity_alert.py` is the same detector as a standalone command line tool, kept for the offline tests.

### IPM package

**From the public IPM registry.** `giftline-command` 1.0.0 is published on the InterSystems package registry ([pm.community.intersystems.com/packages/giftline-command](https://pm.community.intersystems.com/packages/giftline-command), linked from [Open Exchange](https://openexchange.intersystems.com/package/Giftline-Command)). On any SCO instance with IPM and internet access, in the SC namespace:

```
SC> zpm "install giftline-command"
SC> zpm "list"
```

Installation succeeded when the output shows `Activate SUCCESS` and `zpm "list"` lists `giftline-command 1.0.0`. The registry archive was checked on Dec 14, 2026: loaded on a fresh SCO CE `2026.1-1.7.3` container with IPM 0.10.11, it reached `Activate SUCCESS` and `zpm "list"` showed `giftline-command 1.0.0`.

`module.xml` packages Giftline's IRIS side as the `giftline-command` module: every class under `iris/Giftline/`, the `/giftline` REST web app and the Swap Desk planner, copied to `mgr/python/giftline_swap_desk.py` for Embedded Python. The SCO image doesn't ship IPM, so `install.py` adds it first. To load the module by hand into an SCO instance that already has IPM, from the repo folder inside the container:

```
SC> zpm "load /path/to/giftline-command"
```

For a standalone install, download [Giftline Command 1.0.0](https://himanshu748.github.io/giftline-command/giftline-command-1.0.0.tgz) and verify its [SHA-256](https://himanshu748.github.io/giftline-command/giftline-command-1.0.0.tgz.sha256). Copy the archive into `/tmp` on a fresh SCO CE instance with IPM enabled. In the SC terminal run `zpm "load /tmp/giftline-command-1.0.0.tgz"` followed by `zpm "list"`. Expect `Activate SUCCESS` and `giftline-command 1.0.0`. This installs the IRIS classes, REST application, Python planner and weather archive.

The CrunchCo data, cube build, Swap Desk run and dashboard come from `install.py`, since they need the contest dataset loaded first.

### Swap Desk in Embedded Python

`iris/Giftline/SwapDesk.cls` has a `Run()` class method written in Python (`[ Language = python ]`). It reads `SC_Data` straight from IRIS with `iris.sql`, runs the same planner as `service/swap_desk.py` (copied into IRIS as `giftline_swap_desk`), returns the comparison as JSON, and saves one row per recommended recipe change in `Giftline.SwapProposal` when the installer calls it with persistence enabled. `GET /giftline/swap-desk` runs the same calculation without changing persisted proposals or the saved snapshot. On the official snapshot it returns the same $90,845.07 and 8,036 units as the control tower, in about 0.3 seconds inside the SCO container.

### Native SCO dashboard

`iris/Giftline/Dashboard.cls` builds the "Giftline/Sam Monday Morning" dashboard in the SCO user portal from the contest cubes and Giftline's KPIs, with six widgets:

- Swap Desk recipe changes (the `GiftlineSwapDesk` KPI in `iris/Giftline/SwapKPI.cls`, read from `Giftline.SwapProposal`)
- supplier on-time %, requested vs committed (`GiftlineSupplierPerformance` cube)
- inventory by expiration status (`ProductInventoryCube`)
- open orders against their committed ship date (`SalesOrderCube`)
- revenue by basket (`SalesOrderLineCube`)
- outdoor humidity ahead: damp hours, peak and average humidity (`GiftlineWarehouseHumidity`)

SCO ships the `/csp/sc` web app with Analytics switched off, so the installer switches it on; without that the user portal answers "Forbidden". The installer checks that the pivot queries run and the KPI returns rows. Screenshot taken from a fresh install on Dec 13, 2026:

![Native SCO dashboard](docs/sco-dashboard.png)

### Automatic interactive API documentation (Community Opportunity DPI-I-767)

Giftline implements InterSystems Community Opportunity [DPI-I-767 — Automatically Expose Interactive API Documentation](https://ideas.intersystems.com/ideas/DPI-I-767) in `iris/Giftline/AutoDocs.cls`:

- `GET /giftline/openapi.json` (and `?class=<AnyRestClass>`) introspects any compiled `%CSP.REST` subclass's `UrlMap` XData and method doc comments (`%Dictionary.CompiledXData` + `%Dictionary.CompiledMethod`) in real time to emit a valid **OpenAPI 3.0.3** specification (11 routes for `Giftline.REST`).
- `GET /giftline/docs` serves a self-contained, zero-CDN FastAPI-style interactive API explorer so Sam's warehouse IT team, ERP integrators, and contest judges can test `/giftline/next-lot`, `/giftline/swap-desk`, and `/giftline/bi/*` live in the browser without hand-writing a Swagger file.

### Power BI Desktop project (Business Intelligence Visualization)

`bi/powerbi/GiftlineCommand.pbip` is a Power BI Desktop Project (`.pbip` + TMDL semantic model + 3-page interactive report in `report.json`) sourcing live SCO data via Power Query M (`Json.Document(Web.Contents(ApiBaseUrl, ...))`) from five tabular endpoints in `iris/Giftline/BI.cls` (`/giftline/bi/*`, also proxied anonymously at `http://127.0.0.1:8080/api/bi/*`):

- **Supplier Call List:** supplier slicer, requested vs. committed OTIF %, total open risk value, and late/incomplete PO drill-down so Sam can pick a supplier and decide whom to call.
- **Swap Desk & Expiry Cliff:** Swap Desk recipe proposals alongside FEFO inventory expiry buckets (`expired`, `within21Days`, `days22To45`, `healthy`).
- **Warehouse Humidity Watch:** consecutive damp hours (`>= 80% RH`) and hourly forecast curve from `Giftline.Humidity.Reading`.

See [refresh steps and Windows results](bi/README.md) for the tested setup. Power BI Desktop refreshed all five feeds and rendered all three pages using responses captured from SCO on Linux and replayed locally on Windows.

## Bonus Table

| Bonus Title | Proof | Added |
| --- | --- | --- |
| Build Your Own Dataset | New table: [`data/swap-guardrails.csv`](data/swap-guardrails.csv) loaded into the new IRIS table `Giftline.SwapRecipe` ([class](iris/Giftline/SwapRecipe.cls); new columns `signOff`, `labelChange`, `storeNote` per alternate recipe), read by the Embedded Python Swap Desk to route each swap to auto-approval or the buyer and to write the store note ([tests](verification/test_swap_desk.py)). The swaps themselves come from [`data/basket-substitutions.csv`](data/basket-substitutions.csv), 10 alternate recipes added to `SC_Data.BOM`. Verified on a clean SCO CE install: 10 guardrail rows, 8 proposals with sign-off. | + |
| Business Intelligence Visualization | [Power BI project](bi/powerbi/GiftlineCommand.pbip) with five SCO feeds. [Windows Desktop checks](bi/README.md#verification-note) cover supplier filtering, swap proposals, inventory expiry and the hourly humidity forecast. | + |
| Embedded Python | `iris/Giftline/SwapDesk.cls` (`Giftline.SwapDesk.Run()`, `[ Language = python ]`, `/giftline/swap-desk`), `iris/Giftline/BI.cls`, `iris/Giftline/AutoDocs.cls`, and `iris/Giftline/Humidity/Feed.cls` | + |
| Docker Container Usage | [`docker-compose.yml`](docker-compose.yml) + one-command [`install.py`](install.py) launching `intersystems/supplychainorchestrator-community:2026.1-1.7.3` + control tower | + |
| IPM Package Deployment | Published on the public IPM registry as [`giftline-command` 1.0.0](https://pm.community.intersystems.com/packages/giftline-command): `zpm "install giftline-command"` then `zpm "list"` ([install and verify](#ipm-package)). Registry archive checked on a fresh SCO CE instance (`Activate SUCCESS`). Offline copy: [giftline-command-1.0.0.tgz](https://himanshu748.github.io/giftline-command/giftline-command-1.0.0.tgz). | + |
| Online Demo | Live on InterSystems Developer Cloud: <https://giftline-command.developer.iris-cloud.app/> (the full app on SCO with live weather, no login required; [API docs](https://giftline-command.developer.iris-cloud.app/api/docs)). Static snapshot: <https://himanshu748.github.io/giftline-command/> | + |
| Implement an InterSystems Community Idea | [DPI-I-767 — Automatically Expose Interactive API Documentation](https://ideas.intersystems.com/ideas/DPI-I-767) implemented in `iris/Giftline/AutoDocs.cls` and exposed at `/giftline/docs` + `/giftline/openapi.json` | + |
| Find a Bug in Supply Chain Orchestrator | First bug: [#68](https://github.com/intersystems-community/sco-bug-reports/issues/68) a malformed JSON body answers HTTP 500 instead of 400. Second bug: [#69](https://github.com/intersystems-community/sco-bug-reports/issues/69) sorting by `standardCost` returns it as a JSON string. Both reproduced on a fresh SCO CE `2026.1-1.7.3` container. | + |
| Complete the Survey | Submitted the SCO contest participant questionnaire on Dec 14, 2026 with this app's Open Exchange link. | + |
| First Article on Developer Community | Published Dec 14, 2026: https://community.intersystems.com/post/late-supplier-expiring-stock-building-swap-desk-intersystems-supply-chain-orchestrator | + |
| Second Article on Developer Community | Published Dec 14, 2026: https://community.intersystems.com/post/shipping-sco-add-ipm-package-api-docs-write-themselves | + |
| Video | [Sam's Monday morning](https://himanshu748.github.io/giftline-command/giftline-demo.mp4) (3 min 41 sec, 1080p, captioned walkthrough using screens from a working installation). [Video source](video/) | + |

## Repository layout

```text
bi/powerbi/                 Power BI Desktop project (GiftlineCommand.pbip, TMDL model, 3-page report)
bi/README.md                Power BI Desktop setup and refresh instructions
fetch_dataset.py            downloads the official contest CSVs into dataset/ (not committed)
docs/dashboard.png          control tower screenshot (Dec 17, 2026)
docs/sco-dashboard.png      native SCO dashboard screenshot (Dec 13, 2026)
module.xml                  IPM module definition (giftline-command)
iris/Giftline/              ObjectScript fact, cube, REST, KPI and dashboard classes, plus the Embedded Python Swap Desk
iris/kpi-definitions.json   SCO Business KPI definitions
docs/demo-script.md         script for the under-5-minute demo video
docs/giftline-demo.mp4      the demo video
video/                      HyperFrames source for the demo video
service/control_tower.py    correlation engine and small HTTP server
service/humidity_alert.py   standalone humidity detector (offline tests); the live feed is iris/Giftline/Humidity
service/supplier_scoring.py deterministic supplier receipt scoring
service/swap_desk.py        FEFO lot planner, alternate-recipe swaps and Monte Carlo promise confidence
data/                       Giftline's own dataset: basket substitution rules in BOM layout + swap guardrails table
verification/               offline tests and installer proof
web/                        dependency-free dashboard HTML/CSS/JS
install.py                  reproducible one-command installer
docker-compose.yml          local SCO + control-tower orchestration
```

## Reset, update, and uninstall

**Rebuild from scratch**

```bash
python3 -m install
```

**Re-run setup without first removing containers**

```bash
python3 -m install --keep-existing
```

**Stop the demo**

```bash
docker compose down
```

**Stop the demo and remove orphaned containers**

```bash
docker compose down --remove-orphans
```

`.env` is generated locally and intentionally excluded from source control. `.env.example` documents the variable names only.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Dashboard says data is unavailable | installer still running or SCO restarting | wait 30–60 seconds and refresh |
| `401` or a login page on port 52773 | IRIS needs a login | sign in as `giftline` with the password in `.env`, or use the no-login routes on port 8080 (`/api/docs`, `/api/next-lot`, `/api/iris/*`) |
| Image pull fails | registry/network throttling | retry `python3 -m install`; no Docker Hub application image is required |
| Port already in use | another local service on 8080/52773 | edit the published host ports in `docker-compose.yml` |
| Weather lookup unavailable | offline environment or NWS outage | no action needed; bundled archive replay is automatic |

## Data and licensing

The application code is MIT licensed; see [LICENSE](LICENSE). The official contest dataset is downloaded at install time from the organizers' repository, as they requested, and is used under its original MIT license in [CONTEST_DATASET_LICENSE](CONTEST_DATASET_LICENSE). Coordinates and product data are contest/demo data, not real customer data.
