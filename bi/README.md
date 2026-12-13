# Power BI Desktop Project (`GiftlineCommand.pbip`)

This folder contains a Power BI Desktop Project (`.pbip`) using the TMDL semantic model format (`GiftlineCommand.SemanticModel/`) and a three-page interactive report (`GiftlineCommand.Report/report.json`) backed by live InterSystems Supply Chain Orchestrator (SCO) data.

## What Sam can decide with this report

1. **Supplier Call List** — Filter by supplier with the left-hand slicer, compare requested vs. committed OTIF %, see total open purchase risk, and drill into late/incomplete purchase orders to decide whom to call first.
2. **Swap Desk & Expiry Cliff** — Review Swap Desk recipe proposals (revenue, baskets packed, cliff units rescued, first ship date) alongside FEFO inventory expiry buckets (`expired`, `within21Days`, `days22To45`, `healthy`).
3. **Warehouse Humidity Watch** — Track consecutive damp hours (`>= 80% RH`) and peak outdoor humidity from SCO's `Giftline.Humidity.Reading` table.

## How to open and refresh in Power BI Desktop

1. Start Giftline Command locally with `python3 install.py` so SCO (`http://127.0.0.1:52773`) and the control tower (`http://127.0.0.1:8080`) are running.
2. In **Power BI Desktop** (Windows, with Power BI Project `.pbip` preview enabled if on an older build), open:
   `bi/powerbi/GiftlineCommand.pbip`
3. Click **Refresh**. By default, the `ApiBaseUrl` Power Query parameter points to `http://127.0.0.1:8080/api/bi` (anonymous local loopback proxy to live IRIS `/giftline/bi/*` endpoints):
   - `/suppliers`
   - `/purchase-orders`
   - `/swap-desk`
   - `/inventory-expiry?asOf=2026-12-11`
   - `/humidity`
4. To connect **directly to InterSystems IRIS** without the local proxy, change the `ApiBaseUrl` parameter in **Transform data → Edit parameters** to `http://127.0.0.1:52773/giftline/bi` and choose **Basic** authentication with `GIFTLINE_IRIS_USER` and `GIFTLINE_IRIS_PASSWORD` from `.env`.

## Verification note

Power BI Desktop 2.160.1233.0 x64 on Windows Server 2022 refreshed all five feeds using captured responses from SCO CE 2026.1-1.7.3 on Linux, served locally at the URLs above.

- **Supplier Call List** — Selecting Golden Oven Bakery changed requested OTIF from 79.4% to 57.9%, committed OTIF from 52.6% to 49.3%, and open risk from $2.15M to $499.66K. Clearing the selection restored the totals.
- **Swap Desk & Expiry Cliff** — The page showed eight proposals covering 2,587 baskets and a chart with four expiry buckets.
- **Warehouse Humidity Watch** — Scroll horizontally to see the full forecast. The chart evaluates `Peak Humidity %` at each `startsAt` hour. The December 13 capture contained 156 hourly readings with 58 damp hours and a 96% peak. Live forecasts vary.

Run `python3 -m unittest discover -s verification -v` to check model fields and report bindings, including the humidity chart's Y-axis measure.
