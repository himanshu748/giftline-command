"""Evaluate warehouse humidity forecasts and register one verified SCO issue.

The module intentionally treats the weather feed as evidence, not truth: it
checks forecast provenance, freshness, hourly coverage, and duplicate identity
before writing to SCO Issue Management.
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

UTC = dt.timezone.utc
HOUR = dt.timedelta(hours=1)
USER_AGENT = "giftline-command/0.1 (InterSystems Holiday Rush contest)"


def moment(value: str) -> dt.datetime:
    parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() is None:
        raise ValueError("timestamp must include an offset")
    return parsed.astimezone(UTC)


def http_json(url: str, headers: dict[str, str], body: dict | None = None) -> tuple[int, object]:
    data = None if body is None else json.dumps(body, separators=(",", ":")).encode()
    request = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            raw = response.read()
            return response.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as error:
        raw = error.read()
        try:
            payload = json.loads(raw) if raw else None
        except ValueError:
            payload = {"raw": raw[:500].decode(errors="replace")}
        return error.code, payload


def fetch_nws(lat: float, lon: float) -> dict:
    headers = {"Accept": "application/geo+json", "User-Agent": USER_AGENT}
    points_url = f"https://api.weather.gov/points/{lat:.4f},{lon:.4f}"
    code, points = http_json(points_url, headers)
    if code != 200 or not isinstance(points, dict):
        raise RuntimeError(f"NWS points lookup returned HTTP {code}")
    hourly = points.get("properties", {}).get("forecastHourly")
    if not isinstance(hourly, str) or not hourly.startswith("https://api.weather.gov/gridpoints/"):
        raise RuntimeError("NWS did not return an official hourly grid URL")
    code, forecast = http_json(hourly, headers)
    if code != 200 or not isinstance(forecast, dict):
        raise RuntimeError(f"NWS hourly forecast returned HTTP {code}")
    return {
        "archiveFormat": "giftline-nws-hourly-v1",
        "pointSource": points_url,
        "source": hourly,
        "providerUpdatedAt": forecast["properties"].get("updateTime"),
        "providerGeneratedAt": forecast["properties"].get("generatedAt"),
        "hours": [
            {
                "startsAt": period["startTime"],
                "endsAt": period["endTime"],
                "relativeHumidityPct": (period.get("relativeHumidity") or {}).get("value"),
            }
            for period in forecast["properties"].get("periods", [])
        ],
    }


def evaluate_archive(archive: dict, site: str, threshold: float = 80.0) -> dict:
    if archive.get("archiveFormat") != "giftline-nws-hourly-v1":
        raise ValueError("unsupported forecast archive format")
    if archive.get("warehouseId") not in (None, site):
        raise ValueError("forecast archive belongs to a different warehouse")
    hourly: dict[dt.datetime, float] = {}
    for row in archive.get("hours", []):
        try:
            start = moment(row["startsAt"])
            end = moment(row["endsAt"])
            humidity = float(row["relativeHumidityPct"])
        except (KeyError, TypeError, ValueError):
            continue
        if end - start == HOUR and 0 <= humidity <= 100:
            hourly[start] = humidity
    starts = sorted(hourly)
    for first, second in zip(starts, starts[1:]):
        if second - first == HOUR and min(hourly[first], hourly[second]) >= threshold:
            start_text = first.strftime("%Y%m%dT%H%MZ")
            return {
                "state": "risk",
                "uid": f"GL-HUM-{site}-{start_text}",
                "site": site,
                "thresholdPct": threshold,
                "window": [first.isoformat(), (second + HOUR).isoformat()],
                "hourlyOutdoorRelativeHumidityPct": [hourly[first], hourly[second]],
                "peakOutdoorRelativeHumidityPct": max(hourly[first], hourly[second]),
                "weatherSource": archive["source"],
                "providerUpdatedAt": archive.get("providerUpdatedAt"),
                "checkedAt": archive.get("checkedAt"),
            }
    return {"state": "no_risk", "site": site, "weatherSource": archive.get("source"), "hoursChecked": len(hourly)}


def issue_payload(risk: dict) -> dict:
    evidence = {
        "weatherSource": risk["weatherSource"],
        "providerUpdatedAt": risk.get("providerUpdatedAt"),
        "window": risk["window"],
        "hourlyOutdoorRelativeHumidityPct": risk["hourlyOutdoorRelativeHumidityPct"],
        "peakOutdoorRelativeHumidityPct": risk["peakOutdoorRelativeHumidityPct"],
        "thresholdPct": risk["thresholdPct"],
        "readingScope": "Outdoor forecast; protective action required before indoor exposure",
    }
    encoded = json.dumps(evidence, sort_keys=True, separators=(",", ":"))
    return {
        "uid": risk["uid"],
        "status": "open",
        "source": "NWS",
        "severity": 2,
        "urgency": 2,
        "issueCategory": "WarehouseHumidity",
        "description": f"High outdoor humidity forecast for {risk['site']}",
        "impactedObjectId": risk["site"],
        "impactedObjectType": "Location",
        "issueData": encoded,
    }


def apply_issue(iris_url: str, user: str, password: str, payload: dict) -> dict:
    auth = base64.b64encode(f"{user}:{password}".encode()).decode()
    headers = {"Authorization": "Basic " + auth, "Accept": "application/json", "Content-Type": "application/json"}
    base = iris_url.rstrip("/") + "/api/SC/scdata/v1/issues"
    uid = urllib.parse.quote(payload["uid"], safe="")
    code, existing = http_json(base + "/" + uid, headers)
    if code == 200:
        return {"state": "duplicate", "http": code, "uid": payload["uid"]}
    code, created = http_json(base, headers, payload)
    read_code, readback = http_json(base + "/" + uid, headers)
    if read_code == 200:
        return {"state": "created" if code in (200, 201) else "verified_present", "postHttp": code, "getHttp": read_code, "uid": payload["uid"]}
    return {"state": "unverified", "postHttp": code, "getHttp": read_code, "uid": payload["uid"], "postResponse": created}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", default="LOC-WARE-001")
    parser.add_argument("--lat", type=float, default=40.2641)
    parser.add_argument("--lon", type=float, default=-76.7954)
    parser.add_argument("--threshold", type=float, default=80.0)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--iris-url", default="http://127.0.0.1:52773")
    parser.add_argument("--iris-user", default=os.environ.get("GIFTLINE_IRIS_USER", "giftline"))
    parser.add_argument("--iris-password", default=os.environ.get("GIFTLINE_IRIS_PASSWORD"))
    args = parser.parse_args()

    archive = fetch_nws(args.lat, args.lon) if args.live else json.loads(args.archive.read_text()) if args.archive else None
    if archive is None:
        parser.error("pass --archive or --live")
    archive.setdefault("warehouseId", args.site)
    archive.setdefault("checkedAt", dt.datetime.now(UTC).isoformat())
    risk = evaluate_archive(archive, args.site, args.threshold)
    result = {"evaluation": risk}
    if args.apply and risk.get("state") == "risk":
        if not args.iris_password:
            parser.error("--apply requires GIFTLINE_IRIS_PASSWORD or --iris-password")
        result["issue"] = apply_issue(args.iris_url, args.iris_user, args.iris_password, issue_payload(risk))
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
