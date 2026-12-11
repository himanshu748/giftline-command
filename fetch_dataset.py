#!/usr/bin/env python3
"""Download the official CrunchCo contest snapshot into ./dataset.

The organizers asked entries to fetch the dataset instead of committing the CSVs,
so this pulls the 17 files from a pinned commit of the official
sc-developer-contest-setup repository and checks each one against a SHA-256 hash.
Files that are already present and match are left alone, so re-runs work offline.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
import sys
import urllib.request

ROOT = Path(__file__).resolve().parent
DATASET = ROOT / "dataset"
SOURCE_REPO = "isc-chlangle/sc-developer-contest-setup"
SOURCE_COMMIT = "0d839e1ef5915e6890657341d14586da55e49bfe"
BASE_URL = f"https://raw.githubusercontent.com/{SOURCE_REPO}/{SOURCE_COMMIT}/dataset/"

SHA256 = {
    "BOM.csv": "840d398e22e3787031881cc6ba788cf7108c64499f54f41ca6bff1e911a77c16",
    "carriers.csv": "d695064972435872dfd46cdd3e29888eba22b99d1dc3c247952b970f65859d34",
    "customers.csv": "b81852662e326fd924b3231fe566041f185a6e4264d051e755691530128526f3",
    "demandPlan.csv": "a2dba63922291d3984ebfdd737bc74f3830248ce4d3fb9bd367d3c8c4fcd95d3",
    "inventoryThresholds.csv": "43ce0abefbb8a17e045eb98ae79722fa1f2767dc8fde9300d0399d1c90497047",
    "locations.csv": "d11d1ab784af399a3680ebda2fd6a6583256a9888f6579a7f300c7bbad6e6b45",
    "productInventory.csv": "18791bc28acfb60d9817953a66834a31b1417be0d794702c0a09ca5274315104",
    "products.csv": "f94d761d56e7a3d0efee4edc5bdb36565413592c5e1f941d370077978b98de52",
    "purchaseOrderLines.csv": "7a3a2ff748127ff2f2e4744740a2c31e927806a5fd913aa55aa6a8753246de08",
    "purchaseOrders.csv": "86835e24850b17af4c3d89dbeb044234d479276cff82198ef716b465b89788a3",
    "salesOrderLines.csv": "3f3366b587f2eb19a53517fe208662f3e0b62023d812f618ec6ce438ece23496",
    "salesOrders.csv": "c69f348703a51cf5eddb7a8397734d513f77bf786a12e9806473c65badaad0f1",
    "salesShipmentLines.csv": "77244e2237fb9b971f25c6221fa4e8ae69796a2efd84e772ec76907fd8731c53",
    "salesShipments.csv": "36029ccddf1173d4a2b91f51c79fbbd0cdad23180e7912ed8c4f27e4f24dc705",
    "suppliers.csv": "dcda6dc4e0ec31760853ec4651e1a1b28d5cb7ed8fd6bd1bbfe87755a12d7db9",
    "supplyShipmentLines.csv": "74df38c647adc75e397775025e56079981e613de021ce441bb2d8fe25ae28967",
    "supplyShipments.csv": "e36b47be75ba9384c4f289753d9b31daa949ffcf823e5a4809be90283b7cdf88",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fetch_dataset(target: Path = DATASET, *, quiet: bool = False) -> Path:
    target.mkdir(parents=True, exist_ok=True)
    for name, expected in SHA256.items():
        path = target / name
        if path.exists() and sha256(path) == expected:
            continue
        url = BASE_URL + name
        if not quiet:
            print(f"Fetching {name} from {SOURCE_REPO}@{SOURCE_COMMIT[:7]}")
        with urllib.request.urlopen(url, timeout=60) as response:
            data = response.read()
        actual = hashlib.sha256(data).hexdigest()
        if actual != expected:
            raise RuntimeError(f"{name}: checksum mismatch (expected {expected}, got {actual})")
        tmp = path.with_suffix(".part")
        tmp.write_bytes(data)
        tmp.replace(path)
    return target


if __name__ == "__main__":
    try:
        fetch_dataset()
    except Exception as exc:  # noqa: BLE001 - surface a readable error to the reviewer
        sys.exit(f"Dataset download failed: {exc}")
    print(f"Official snapshot ready in {DATASET} ({len(SHA256)} files, checksums verified)")
