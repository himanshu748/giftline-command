/// Weather source adapter, written in Embedded Python: fetches the US National Weather Service
/// hourly forecast for a warehouse, falls back to the archived forecast shipped with Giftline when
/// the service can't be reached, and stores each hour in Giftline.Humidity.Reading.
Class Giftline.Humidity.Feed Extends %RegisteredObject
{

ClassMethod Ingest(locationId As %String, latitude As %Numeric, longitude As %Numeric, archivePath As %String = "", threshold As %Numeric = 80, live As %Boolean = 1) As %String [ Language = python ]
{
import datetime as dt
import json
import urllib.request
import uuid

import iris

UTC = dt.timezone.utc
HOUR = dt.timedelta(hours=1)
AGENT = "giftline-command/1.0 (InterSystems Holiday Rush contest)"

def get(url):
    request = urllib.request.Request(url, headers={"Accept": "application/geo+json", "User-Agent": AGENT})
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.loads(response.read())

def moment(text):
    value = dt.datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    if value.utcoffset() is None:
        raise ValueError("timestamp without offset")
    return value.astimezone(UTC)

feed = None
error = None
if live:
    try:
        points = get(f"https://api.weather.gov/points/{float(latitude):.4f},{float(longitude):.4f}")
        hourly_url = points["properties"]["forecastHourly"]
        if not str(hourly_url).startswith("https://api.weather.gov/gridpoints/"):
            raise ValueError("unexpected forecast URL")
        forecast = get(hourly_url)
        feed = {
            "source": "nws-live",
            "url": hourly_url,
            "updated": forecast["properties"].get("updateTime"),
            "hours": [
                {"startsAt": p["startTime"], "endsAt": p["endTime"], "rh": (p.get("relativeHumidity") or {}).get("value")}
                for p in forecast["properties"].get("periods", [])
            ],
        }
    except Exception as exc:  # network down, blocked or malformed: use the archive
        error = f"{type(exc).__name__}: {exc}"[:200]
if feed is None:
    if not archivePath:
        raise RuntimeError("weather service unreachable and no archive configured: " + str(error))
    with open(archivePath, encoding="utf-8") as handle:
        archive = json.load(handle)
    if archive.get("archiveFormat") != "giftline-nws-hourly-v1":
        raise ValueError("unsupported archive format")
    if archive.get("warehouseId") not in (None, locationId):
        raise ValueError("archive belongs to another warehouse")
    feed = {
        "source": "nws-archive",
        "url": archive.get("source"),
        "updated": archive.get("providerUpdatedAt"),
        "hours": [{"startsAt": h["startsAt"], "endsAt": h["endsAt"], "rh": h.get("relativeHumidityPct")} for h in archive.get("hours", [])],
    }

hours = {}
for row in feed["hours"]:
    try:
        start, end, rh = moment(row["startsAt"]), moment(row["endsAt"]), float(row["rh"])
    except (KeyError, TypeError, ValueError):
        continue
    if end - start == HOUR and 0 <= rh <= 100:
        hours[start] = rh
if not hours:
    raise ValueError("weather feed had no usable hourly readings")

starts = sorted(hours)
damp = set()
for first, second in zip(starts, starts[1:]):
    if second - first == HOUR and min(hours[first], hours[second]) >= float(threshold):
        damp.update((first, second))

batch = dt.datetime.now(UTC).strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:6]
now = dt.datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S")
current = list(iris.sql.exec("SELECT COUNT(*) FROM Giftline_Humidity.Reading WHERE LocationId = ? AND IsCurrent = 1", locationId))[0][0]
if current:  # an UPDATE that touches no rows raises SQLCODE 100 in Embedded Python
    iris.sql.exec("UPDATE Giftline_Humidity.Reading SET IsCurrent = 0 WHERE LocationId = ? AND IsCurrent = 1", locationId)
insert = ("INSERT INTO Giftline_Humidity.Reading (LocationId, StartsAt, RelativeHumidity, InDampRun, IsCurrent, Source, FeedUrl, ProviderUpdatedAt, IngestedAt, BatchId) "
          "VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?, ?)")
for start in starts:
    iris.sql.exec(insert, locationId, start.strftime("%Y-%m-%d %H:%M:%S"), hours[start], 1 if start in damp else 0,
                  feed["source"], feed["url"], feed["updated"] or "", now, batch)

first_damp = min(damp).isoformat() if damp else None
window = None
if damp:
    first = min(damp)
    window = {"window": [first.isoformat(), (first + 2 * HOUR).isoformat()],
              "hourlyOutdoorRelativeHumidityPct": [hours[first], hours[first + HOUR]],
              "peakOutdoorRelativeHumidityPct": max(hours[h] for h in damp)}
return json.dumps({
    "locationId": locationId,
    "source": feed["source"],
    "liveError": error,
    "feedUrl": feed["url"],
    "providerUpdatedAt": feed["updated"],
    "batchId": batch,
    "hoursIngested": len(starts),
    "dampHours": len(damp),
    "firstDampHour": first_damp,
    "peakHumidity": max(hours.values()),
    "thresholdPct": float(threshold),
    "firstDampWindow": window,
})
}

}
