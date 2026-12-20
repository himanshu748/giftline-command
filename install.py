#!/usr/bin/env python3
"""Install Giftline Command into a disposable local SCO Community Edition demo."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import string
import subprocess
import sys
import time
import urllib.error
import urllib.request
import base64

from fetch_dataset import fetch_dataset

ROOT = Path(__file__).resolve().parent
DATASET = ROOT / "dataset"
BUILD = ROOT / ".build"
# Where install.py reaches the IRIS web server; the live demo image moves it off 52773.
IRIS_HTTP = os.environ.get("GIFTLINE_IRIS_HTTP", "http://127.0.0.1:52773").rstrip("/")
IMAGE = "containers.intersystems.com/intersystems/supplychainorchestrator-community:2026.1-1.7.3"

# filename, target SC_Data table, CSV-header -> target-column map. Only columns the
# application uses are staged; the rest of SCO's wide data model remains empty.
TABLE_SPECS = [
    ("locations.csv", "Location", {"ID": "uid", "Name": "name", "Type": "type", "Status": "status", "Street": "street", "City": "city", "State": "stateProvince", "Country": "country", "Zip": "postalCode", "Coordinates": "coordinates"}),
    ("products.csv", "Product", {"ID": "uid", "Name": "name", "Type": "type", "Brand": "productBrand", "Category": "productCategory", "Family": "productFamily"}),
    ("carriers.csv", "Carrier", {"ID": "uid", "Name": "name", "Type": "type", "Status": "status"}),
    ("suppliers.csv", "Supplier", {"ID": "uid", "Name": "name", "Type": "type", "Status": "status", "PrimaryLocation": "primaryLocationId"}),
    ("customers.csv", "Customer", {"ID": "uid", "Name": "name", "Type": "type", "Status": "status", "PrimaryLocation": "primaryLocationId"}),
    ("BOM.csv", "BOM", {"bomid": "uid", "ProductId": "productId", "ItemId": "itemId", "Parent Item Id": "parentItemId", "Quantity": "quantity", "Unit of Measure": "unitOfMeasure", "Is Alternate": "isAlternate", "SubstituteFor": "substituteFor"}),
    ("inventoryThresholds.csv", "InventoryThreshold", {"id": "uid", "LocationId": "siteLocationId", "ProductId": "productId", "UpperThreshold": "quantityUpperThreshold", "LowerThreshold": "quantityLowerThreshold"}),
    ("demandPlan.csv", "DemandPlan", {"ID": "uid", "Product": "productId", "Location": "locationId", "StartDate": "startDate", "PeriodLength": "timeFrameDays", "Quantity": "quantity", "QuantityUOM": "quantityUom"}),
    ("productInventory.csv", "ProductInventory", {"id": "uid", "LocationId": "siteLocationId", "ProductId": "productId", "Quantity": "quantity", "UoM": "quantityUom", "ExpirationDate": "expirationDate"}),
    ("purchaseOrders.csv", "PurchaseOrder", {"ID": "uid", "SupplierId": "supplierId", "Status": "orderStatus", "PlacedDate": "orderPlacedDate", "ShipTo": "shipToLocationId", "OrderValue": "orderValue", "ValueCurrency": "orderCurrency", "RequestShipDate": "requestedShipDate", "RequestedDeliveryDate": "requestedDeliveryDate"}),
    ("purchaseOrderLines.csv", "PurchaseOrderLine", {"ID": "uid", "OrderId": "purchaseOrderId", "lineNumber": "lineNumber", "ProductId": "productId", "Quantity": "quantity", "UoM": "unitOfMeasure", "Status": "status", "Value": "value", "Currency": "valueCurrency"}),
    ("supplyShipments.csv", "SupplyShipment", {"ID": "uid", "SupplierId": "supplierId", "Status": "status", "CarrierID": "carrierId", "OriginId": "originLocationId", "DestinationId": "destinationLocationId", "ShipDate": "actualShipDate", "ETA": "updatedEta", "DeliveryDate": "deliveredDateTime", "RequestedDeliveryDate": "requestedTimeOfArrival", "CommittedDeliveryDate": "committedTimeOfArrival", "TransportMode": "transportMode", "LatestCoordinate": "latestCoordinate"}),
    ("supplyShipmentLines.csv", "SupplyShipmentLine", {"ID": "uid", "ShipmentId": "supplyShipmentId", "lineNumber": "lineNumber", "OrderLineId": "purchaseOrderLineId", "OrderId": "purchaseOrderId", "OrderLineNumber": "purchaseOrderLineNumber", "ProductId": "productId", "Quantity": "quantityShipped", "UoM": "unitOfMeasure"}),
    ("salesOrders.csv", "SalesOrder", {"ID": "uid", "CustomerId": "customerId", "Status": "orderStatus", "PlacedDate": "orderPlacedDate", "ShipTo": "shipToLocationId", "OrderValue": "orderValue", "ValueCurrency": "orderCurrency", "RequestShipDate": "requestedShipDate", "RequestedDeliveryDate": "requestedDeliveryDate", "CommittedShipDate": "committedShipDate", "CommittedDeliveryDate": "committedDeliveryDate"}),
    ("salesOrderLines.csv", "SalesOrderLine", {"ID": "uid", "OrderId": "salesOrderId", "lineNumber": "lineNumber", "ProductId": "productId", "Quantity": "quantity", "UoM": "unitOfMeasure", "Status": "status", "Value": "value", "Currency": "valueCurrency"}),
    ("salesShipments.csv", "SalesShipment", {"ID": "uid", "CustomerId": "customerId", "Status": "status", "CarrierID": "carrierId", "OriginId": "originLocationId", "DestinationId": "destinationLocationId", "ShipDate": "actualShipDate", "ETA": "updatedEta", "DeliveryDate": "deliveredDateTime", "RequestedDeliveryDate": "requestedTimeOfArrival", "CommittedDeliveryDate": "committedTimeOfArrival", "TransportMode": "transportMode", "LatestCoordinate": "latestCoordinate"}),
    ("salesShipmentLines.csv", "SalesShipmentLine", {"ID": "uid", "ShipmentId": "salesShipmentId", "lineNumber": "lineNumber", "OrderLineId": "salesOrderLineId", "OrderId": "salesOrderId", "OrderLineNumber": "salesOrderLineNumber", "ProductId": "productId", "Quantity": "quantityShipped", "UoM": "unitOfMeasure"}),
]


def run(command: list[str], *, input_text: str | None = None, timeout: int = 60, check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(command, input=input_text, text=True, capture_output=True, timeout=timeout)
    if check and result.returncode:
        raise RuntimeError((result.stderr or result.stdout or "command failed").strip())
    return result


def os_quote(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def iris(container: str, commands: list[str], *, namespace: str = "SC", timeout: int = 120, sensitive: bool = False) -> str:
    script = "\n".join([*commands, 'write "GIFTLINE:OK",!', "halt", ""])
    result = run(["docker", "exec", "-i", container, "iris", "session", "IRIS", "-U", namespace], input_text=script, timeout=timeout)
    output = result.stdout
    errors = [line for line in output.splitlines() if any(token in line for token in ("ERROR #", "<SYNTAX>", "<UNDEFINED>", "<CLASS DOES NOT EXIST>", "GIFTLINE:ERROR"))]
    if "GIFTLINE:OK" not in output or errors:
        detail = "" if sensitive else "\n" + "\n".join(errors[:6])
        raise RuntimeError("IRIS setup step failed" + detail)
    return output


def docker_compose(*args: str, timeout: int = 120) -> str:
    return run(["docker", "compose", *args], timeout=timeout).stdout


def wait_for_iris(container: str) -> None:
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        probe = subprocess.run(["docker", "exec", container, "iris", "list"], text=True, capture_output=True, timeout=10)
        if probe.returncode == 0 and "running" in probe.stdout.lower():
            return
        time.sleep(2)
    raise RuntimeError("SCO Community Edition did not become ready")


def bit(value: str) -> str:
    return {"YES": "1", "NO": "0", "TRUE": "1", "FALSE": "0", "": ""}.get(value.strip().upper(), value)


def stage_csvs() -> dict[str, int]:
    shutil.rmtree(BUILD / "load", ignore_errors=True)
    (BUILD / "load").mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    for filename, table, mapping in TABLE_SPECS:
        source = DATASET / filename
        target = BUILD / "load" / f"{table}.csv"
        columns = list(dict.fromkeys(mapping.values()))
        if table == "Location":
            columns += ["latitude", "longitude"]
        if table == "DemandPlan":
            columns += ["DailyDemand"]
        sources = [source]
        if table == "BOM":
            # Giftline's own dataset: alternate basket recipes in the official BOM layout.
            sources.append(ROOT / "data" / "basket-substitutions.csv")
        with target.open("w", newline="", encoding="utf-8") as out:
            writer = csv.DictWriter(out, fieldnames=columns, extrasaction="ignore")
            writer.writeheader()
            count = 0
            for row in (row for path in sources for row in csv.DictReader(path.open(newline="", encoding="utf-8-sig"))):
                staged = {target_col: row.get(source_col, "") for source_col, target_col in mapping.items()}
                if table == "BOM":
                    staged["isAlternate"] = bit(staged.get("isAlternate", ""))
                if table == "Location" and row.get("Coordinates"):
                    pieces = [piece.strip() for piece in row["Coordinates"].split(",")]
                    if len(pieces) == 2:
                        staged["latitude"], staged["longitude"] = pieces
                if table == "DemandPlan":
                    try:
                        quantity = float(staged["quantity"])
                        days = float(staged["timeFrameDays"])
                        staged["DailyDemand"] = str(round(quantity / days, 4)) if days else ""
                    except (ValueError, KeyError, ZeroDivisionError):
                        pass
                writer.writerow(staged)
                count += 1
        counts[table] = count
    return counts


def quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def load_table_sql(table: str, columns: list[str]) -> str:
    names = ",".join(quote_ident(column) for column in columns)
    return f"LOAD DATA FROM FILE '/tmp/giftline-load/{table}.csv' INTO SC_Data.{quote_ident(table)}({names}) VALUES ({names}) USING {{\"from\":{{\"file\":{{\"header\":\"1\"}}}}}}"


def execute_loads(container: str, counts: dict[str, int]) -> None:
    run(["docker", "exec", container, "rm", "-rf", "/tmp/giftline-load"], check=False)
    run(["docker", "cp", str(BUILD / "load"), f"{container}:/tmp/giftline-load"])
    for filename, table, mapping in TABLE_SPECS:
        columns = list(dict.fromkeys(mapping.values()))
        if table == "Location":
            columns += ["latitude", "longitude"]
        if table == "DemandPlan":
            columns += ["DailyDemand"]
        sql = load_table_sql(table, columns)
        commands = [
            f"set sql={os_quote(sql)}",
            "set st=##class(%SQL.Statement).%New(),sc=st.%Prepare(sql)",
            'if $SYSTEM.Status.IsError(sc) write "GIFTLINE:ERROR:prepare:' + table + '",! halt',
            "set rs=st.%Execute()",
            'if rs.%SQLCODE<0 write "GIFTLINE:ERROR:load:' + table + ':",rs.%SQLCODE,! halt',
        ]
        iris(container, commands, timeout=180)


def verify_counts(container: str, counts: dict[str, int]) -> None:
    checks = []
    for table in counts:
        query = f"SELECT COUNT(*) FROM SC_Data.{table}"
        checks.append(f"set rs=##class(%SQL.Statement).%ExecDirect(,{os_quote(query)}) do rs.%Next() write \"GIFTLINE:COUNT:{table}:\",rs.%GetData(1),!")
    output = iris(container, checks, timeout=90)
    observed = {}
    for line in output.splitlines():
        if line.startswith("GIFTLINE:COUNT:"):
            _, _, table, count = line.strip().split(":", 3)
            observed[table] = int(count)
    missing = {table: (expected, observed.get(table)) for table, expected in counts.items() if observed.get(table) != expected}
    if missing:
        raise RuntimeError(f"Loaded row counts differ from the fixture: {missing}")


IPM_VERSION = "0.10.11"
IPM_INSTALLER = f"https://pm.community.intersystems.com/packages/zpm/{IPM_VERSION}/installer"
IPM_INSTALLER_SHA256 = "dd992e92e0958c5cbcb304d7cb73abece561a1b35e76bf1e83746e5fdc070908"


def ensure_ipm(container: str) -> bool:
    """Install InterSystems Package Manager into %SYS if it is missing. Returns False if it can't be fetched."""
    probe = run(["docker", "exec", "-i", container, "iris", "session", "IRIS", "-U", "SC"],
                input_text='write "IPM:",##class(%Dictionary.CompiledClass).%ExistsId("%IPM.Main"),!\nhalt\n', timeout=60)
    if "IPM:1" in probe.stdout:
        return True
    BUILD.mkdir(parents=True, exist_ok=True)
    target = BUILD / "zpm-installer.xml"
    try:
        with urllib.request.urlopen(IPM_INSTALLER, timeout=60) as response:
            payload = response.read()
    except (urllib.error.URLError, OSError) as error:
        print(f"IPM installer unavailable ({error}); compiling the classes directly instead.")
        return False
    if hashlib.sha256(payload).hexdigest() != IPM_INSTALLER_SHA256:
        raise RuntimeError("IPM installer checksum mismatch; refusing to load it")
    target.write_bytes(payload)
    run(["docker", "cp", str(target), f"{container}:/tmp/zpm-installer.xml"])
    iris(container, [
        'set sc=$SYSTEM.OBJ.Load("/tmp/zpm-installer.xml","ck")',
        'if $SYSTEM.Status.IsError(sc) write "GIFTLINE:ERROR:ipm-install",! halt',
        'zpm "enable -map -globally"',
    ], namespace="%SYS", timeout=300)
    return True


def compile_classes(container: str) -> str:
    """Install Giftline's IRIS code as an IPM module (module.xml); fall back to a direct compile without IPM."""
    run(["docker", "exec", "-u", "root", container, "rm", "-rf", "/tmp/giftline-module"])
    run(["docker", "exec", container, "mkdir", "-p", "/tmp/giftline-module/service"])
    run(["docker", "cp", str(ROOT / "module.xml"), f"{container}:/tmp/giftline-module/module.xml"])
    run(["docker", "cp", str(ROOT / "iris"), f"{container}:/tmp/giftline-module/iris"])
    for name in ("swap_desk.py", "nws-hourly-archive.json"):
        run(["docker", "cp", str(ROOT / "service" / name), f"{container}:/tmp/giftline-module/service/{name}"])
    run(["docker", "exec", container, "mkdir", "-p", "/tmp/giftline-module/data"])
    run(["docker", "cp", str(ROOT / "data" / "swap-guardrails.csv"), f"{container}:/tmp/giftline-module/data/swap-guardrails.csv"])
    if ensure_ipm(container):
        result = run(["docker", "exec", "-i", container, "iris", "session", "IRIS", "-U", "SC"],
                     input_text='zpm "load /tmp/giftline-module"\nhalt\n', timeout=300)
        if "giftline-command]\tActivate SUCCESS" not in result.stdout or "ERROR" in result.stdout:
            tail = "\n".join(result.stdout.splitlines()[-12:])
            raise RuntimeError("IPM module install failed\n" + tail)
        return f"IPM {IPM_VERSION} (zpm load of module.xml)"
    # Same files the module's FileCopy steps place, then every class under iris/Giftline.
    run(["docker", "exec", "-u", "root", container, "sh", "-c",
         "cp /tmp/giftline-module/service/swap_desk.py /usr/irissys/mgr/python/giftline_swap_desk.py && "
         "cp /tmp/giftline-module/service/nws-hourly-archive.json /usr/irissys/mgr/python/giftline_nws_archive.json && "
         "cp /tmp/giftline-module/data/swap-guardrails.csv /usr/irissys/mgr/python/giftline_swap_guardrails.csv && "
         "chown irisowner /usr/irissys/mgr/python/giftline_*"])
    iris(container, [
        'set sc=$SYSTEM.OBJ.LoadDir("/tmp/giftline-module/iris/Giftline","ck",,1)',
        'if $SYSTEM.Status.IsError(sc) write "GIFTLINE:ERROR:compile",! halt',
        'set sc=##class(Giftline.SwapRecipe).LoadDefaults()',
        'if $SYSTEM.Status.IsError(sc) write "GIFTLINE:ERROR:guardrails",! halt',
        'set sc=##class(Giftline.REST).Install()',
        'if $SYSTEM.Status.IsError(sc) write "GIFTLINE:ERROR:webapp",! halt',
    ], timeout=180)
    return "direct compile (IPM unavailable)"


def write_fact_csv() -> int:
    sys.path.insert(0, str(ROOT / "service"))
    from supplier_scoring import score_supplier_facts

    facts = score_supplier_facts(DATASET)
    path = BUILD / "load" / "SupplierFact.csv"
    columns = ["snapshotDate", "purchaseOrderId", "supplierId", "supplierName", "requestedDue", "requestedOnTime", "committedDue", "committedOnTime", "requestedBucket", "committedBucket", "orderValue", "openRiskValue", "daysLate", "completedDate"]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(facts)
    return len(facts)


def load_supplier_facts(container: str) -> int:
    count = write_fact_csv()
    run(["docker", "cp", str(BUILD / "load" / "SupplierFact.csv"), f"{container}:/tmp/giftline-load/SupplierFact.csv"])
    columns = ["snapshotDate", "purchaseOrderId", "supplierId", "supplierName", "requestedDue", "requestedOnTime", "committedDue", "committedOnTime", "requestedBucket", "committedBucket", "orderValue", "openRiskValue", "daysLate", "completedDate"]
    names = ",".join(quote_ident(column) for column in columns)
    sql = f"LOAD DATA FROM FILE '/tmp/giftline-load/SupplierFact.csv' INTO Giftline.\"SupplierFact\"({names}) VALUES ({names}) USING {{\"from\":{{\"file\":{{\"header\":\"1\"}}}}}}"
    iris(container, [
        "set sc=##class(Giftline.SupplierFact).Clear()",
        'if $SYSTEM.Status.IsError(sc) write "GIFTLINE:ERROR:fact-clear",! halt',
        f"set sql={os_quote(sql)}",
        "set st=##class(%SQL.Statement).%New(),sc=st.%Prepare(sql)",
        'if $SYSTEM.Status.IsError(sc) write "GIFTLINE:ERROR:fact-prepare",! halt',
        "set rs=st.%Execute()",
        'if rs.%SQLCODE<0 write "GIFTLINE:ERROR:fact-load:",rs.%SQLCODE,! halt',
        'set sc=##class(%DeepSee.Utils).%BuildCube("GiftlineSupplierPerformance",0,0)',
        'if $SYSTEM.Status.IsError(sc) write "GIFTLINE:ERROR:cube-build",! halt',
    ], timeout=180)
    return count


def build_swap_desk_and_dashboard(container: str) -> None:
    iris(container, [
        'set n=##class(Giftline.SwapRecipe).Load()',
        'if n<10 write "GIFTLINE:ERROR:guardrails:",n,! halt',
        'try { set json=##class(Giftline.SwapDesk).Run("2026-12-11") } catch ex { write "GIFTLINE:ERROR:swap-desk:",ex.DisplayString(),! halt }',
        'if $length($get(json))<100 write "GIFTLINE:ERROR:swap-desk-empty",! halt',
        "set sc=##class(Giftline.Humidity.Setup).PrepareCube()",
        'if $SYSTEM.Status.IsError(sc) write "GIFTLINE:ERROR:humidity-cube",! halt',
        "set sc=##class(Giftline.Dashboard).Install()",
        'if $SYSTEM.Status.IsError(sc) write "GIFTLINE:ERROR:dashboard",! halt',
    ], timeout=180)


def verify_swap_desk(user: str, password: str) -> dict:
    code, payload = http_json(IRIS_HTTP + "/giftline/swap-desk?asOf=2026-12-11", user, password)
    if code != 200 or not isinstance(payload, dict) or "comparison" not in payload:
        raise RuntimeError(f"Swap Desk REST verification failed with HTTP {code}: {payload}")
    return {"engine": payload.get("engine"), **payload["comparison"], "swapRecipes": len(payload.get("cards") or [])}


def create_service_user(container: str, user: str, password: str) -> None:
    fields = ",".join(os_quote(value) for value in (user, "%All", password, "Giftline local demo service", "SC", "", ""))
    iris(container, [
        f"set sc=##class(Security.Users).Create({fields},0,1,\"\")",
        'if $SYSTEM.Status.IsError(sc) write "GIFTLINE:ERROR:user",! halt',
    ], namespace="%SYS", sensitive=True)
    iris(container, [
        "set sc=##class(Giftline.REST).Install()",
        'if $SYSTEM.Status.IsError(sc) write "GIFTLINE:ERROR:webapp",! halt',
    ])


def http_json(url: str, user: str, password: str, body: dict | None = None) -> tuple[int, object]:
    auth = base64.b64encode(f"{user}:{password}".encode()).decode()
    data = None if body is None else json.dumps(body, separators=(",", ":")).encode()
    request = urllib.request.Request(url, data=data, headers={"Authorization": "Basic " + auth, "Content-Type": "application/json", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            raw = response.read()
            return response.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as error:
        raw = error.read()
        try:
            payload = json.loads(raw) if raw else {"raw": raw.decode(errors="replace")}
        except ValueError:
            payload = {"raw": raw.decode(errors="replace")}
        return error.code, payload


def register_kpis(user: str, password: str) -> list[str]:
    definitions = json.loads((ROOT / "iris" / "kpi-definitions.json").read_text())
    base = IRIS_HTTP + "/api/SC/scbi/v1/kpi"
    names = []
    for definition in definitions:
        code, payload = http_json(base + "/definitions", user, password, definition)
        if code not in (200, 201):
            raise RuntimeError(f"KPI registration failed for {definition['name']} with HTTP {code}: {payload}")
        code, values = http_json(base + "/values/" + definition["name"], user, password)
        if code != 200 or not isinstance(values, dict) or not values.get("values"):
            raise RuntimeError(f"KPI value verification failed for {definition['name']} with HTTP {code}: {values}")
        names.append(definition["name"])
    return names


def run_humidity_feed(container: str) -> dict:
    """Add the humidity feed to SCO's interoperability production and wait for its first poll."""
    iris(container, [
        "set sc=##class(Giftline.Humidity.Setup).Install()",
        'if $SYSTEM.Status.IsError(sc) write "GIFTLINE:ERROR:humidity-production:",$SYSTEM.Status.GetErrorText(sc),! halt',
    ], timeout=180)
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        out = run(["docker", "exec", "-i", container, "iris", "session", "IRIS", "-U", "SC"],
                  input_text='write "POLL:",##class(Giftline.Humidity.Setup).LastPoll(),!\nhalt\n', timeout=60).stdout
        line = next((row for row in out.splitlines() if row.startswith("POLL:")), "POLL:")
        if line[5:].strip():
            poll = json.loads(line[5:])
            if poll.get("issue") in ("opened", "refreshed", "reopened", "closed", "none"):
                return {"production": "SC.Core.BP.SCDefaultProduction", "service": "Giftline Humidity Feed",
                        "operation": "Giftline Humidity Ingest", "kpi": "GiftlineDampHoursAhead", **poll}
        time.sleep(3)
    raise RuntimeError("The humidity feed did not report a poll within 2 minutes")


def verify_rest(user: str, password: str) -> dict:
    auth = base64.b64encode(f"{user}:{password}".encode()).decode()
    url = IRIS_HTTP + "/giftline/next-lot?sku=PART002&location=LOC-WARE-001&asOf=2026-12-11"
    request = urllib.request.Request(url, headers={"Authorization": "Basic " + auth, "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.loads(response.read())


def verify_auto_docs(user: str, password: str) -> dict:
    code, spec = http_json(IRIS_HTTP + "/giftline/openapi.json", user, password)
    if code != 200 or not isinstance(spec, dict) or spec.get("openapi") != "3.0.3":
        raise RuntimeError(f"AutoDocs OpenAPI verification failed with HTTP {code}: {spec}")
    paths = spec.get("paths") or {}
    if "/next-lot" not in paths or "/swap-desk" not in paths:
        raise RuntimeError(f"AutoDocs OpenAPI spec missing expected routes: {sorted(paths)}")
    auth = base64.b64encode(f"{user}:{password}".encode()).decode()
    req = urllib.request.Request(IRIS_HTTP + "/giftline/docs", headers={"Authorization": "Basic " + auth})
    with urllib.request.urlopen(req, timeout=15) as response:
        html_body = response.read().decode("utf-8", errors="replace")
        if response.status != 200 or "DPI-I-767" not in html_body:
            raise RuntimeError("AutoDocs /giftline/docs HTML verification failed")
    return {
        "idea": "DPI-I-767",
        "docsUrl": "http://127.0.0.1:52773/giftline/docs",
        "openApiUrl": "http://127.0.0.1:52773/giftline/openapi.json",
        "openapiVersion": spec.get("openapi"),
        "routeCount": len(paths),
    }


def verify_bi_feeds(user: str, password: str) -> dict:
    feeds = {
        "suppliers": "/giftline/bi/suppliers",
        "purchaseOrders": "/giftline/bi/purchase-orders",
        "swapProposals": "/giftline/bi/swap-desk",
        "inventoryExpiry": "/giftline/bi/inventory-expiry?asOf=2026-12-11",
        "humidity": "/giftline/bi/humidity",
    }
    counts: dict[str, int] = {}
    for name, path in feeds.items():
        code, payload = http_json(IRIS_HTTP + path, user, password)
        if code != 200 or not isinstance(payload, list) or not payload:
            raise RuntimeError(f"BI feed {path} verification failed with HTTP {code}")
        counts[name] = len(payload)
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep-existing", action="store_true", help="do not recreate the demo containers")
    args = parser.parse_args()

    if not shutil.which("docker"):
        raise SystemExit("Docker is required")
    env_path = ROOT / ".env"
    if not env_path.exists():
        alphabet = string.ascii_letters + string.digits
        password = "Gl!" + "".join(secrets.choice(alphabet) for _ in range(24)) + "7"
        env_path.write_text(f"GIFTLINE_IRIS_USER=giftline\nGIFTLINE_IRIS_PASSWORD={password}\n")
        env_path.chmod(0o600)
    env = dict(line.split("=", 1) for line in env_path.read_text().splitlines() if "=" in line)
    user, password = env["GIFTLINE_IRIS_USER"], env["GIFTLINE_IRIS_PASSWORD"]

    os.chdir(ROOT)
    if not args.keep_existing:
        docker_compose("down", "--remove-orphans", timeout=60)
    docker_compose("up", "-d", "sco", timeout=240)
    wait_for_iris("giftline-sco")

    print("Fetching the official CrunchCo snapshot (pinned commit, SHA-256 checked)...")
    fetch_dataset(DATASET)

    print("Loading CrunchCo snapshot into native SC_Data tables...")
    counts = stage_csvs()
    execute_loads("giftline-sco", counts)
    verify_counts("giftline-sco", counts)

    print("Compiling Giftline IRIS classes...")
    packaging = compile_classes("giftline-sco")
    fact_count = load_supplier_facts("giftline-sco")
    print("Running Swap Desk inside IRIS and building the native dashboard...")
    build_swap_desk_and_dashboard("giftline-sco")
    create_service_user("giftline-sco", user, password)

    print("Registering native SCO Business KPIs...")
    kpis = register_kpis(user, password)
    weather = run_humidity_feed("giftline-sco")
    next_lot = verify_rest(user, password)
    swap = verify_swap_desk(user, password)
    auto_docs = verify_auto_docs(user, password)
    bi_feeds = verify_bi_feeds(user, password)

    print("Starting the control tower...")
    docker_compose("up", "-d", "control", timeout=120)

    summary = {
        "dashboard": "http://127.0.0.1:8080",
        "irisRestApi": "http://127.0.0.1:52773/giftline",
        "managementPortal": "http://127.0.0.1:52773/csp/sys/%25CSP.Portal.Home.zen?$NAMESPACE=SC",
        "loadedRows": counts,
        "supplierFacts": fact_count,
        "nativeBusinessKpis": kpis,
        "sampleNextLot": next_lot,
        "humidity": weather,
        "swapDesk": swap,
        "autoDocs": auto_docs,
        "biFeeds": bi_feeds,
        "packaging": packaging,
        "nativeDashboard": "http://127.0.0.1:52773/csp/sc/_DeepSee.UserPortal.DashboardViewer.zen?DASHBOARD=Giftline/Sam%20Monday%20Morning.dashboard",
    }
    (ROOT / "verification" / "install-summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True))
    print(json.dumps(summary, indent=2, sort_keys=True))
    print(
        "\nGiftline Command is ready.\n"
        "  Control tower (start here):  http://127.0.0.1:8080\n"
        "  Interactive API docs:        http://127.0.0.1:8080/api/docs\n"
        "  Native SCO dashboard:        " + summary["nativeDashboard"] + "\n"
        "  Management portal:           " + summary["managementPortal"] + "\n"
        f"  IRIS sign-in for the portal and native dashboard: user {user}, password in .env (GIFTLINE_IRIS_PASSWORD)\n"
        "  Proof of this install:       verification/install-summary.json"
    )


if __name__ == "__main__":
    main()
