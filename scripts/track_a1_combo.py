#!/usr/bin/env python3
"""Price and stock tracker for Bambu Lab A1 Combo across authorized Indian dealers."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"
CONFIG_PATH = REPO_ROOT / "config.json"
HISTORY_PATH = DATA_DIR / "price_history.json"
ALERTS_LOG_PATH = DATA_DIR / "alerts.log"
DEFAULT_TARGET_INR = 42000.0
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) PriceTracker/1.0"

STORES: list[dict[str, str]] = [
    {
        "id": "robocraze",
        "name": "Robocraze",
        "kind": "shopify_js",
        "url": "https://robocraze.com/products/bambu-lab-a1-combo-3d-printer.js",
        "product_url": "https://robocraze.com/products/bambu-lab-a1-combo-3d-printer",
    },
    {
        "id": "ideal3d",
        "name": "Ideal 3D",
        "kind": "shopify_js",
        "url": "https://ideal3d.in/products/bambu-lab-a1-combo-3d-printer.js",
        "product_url": "https://ideal3d.in/products/bambu-lab-a1-combo-3d-printer",
    },
    {
        "id": "3idea",
        "name": "3idea Technology",
        "kind": "html_meta",
        "url": "https://www.3idea.in/product-detail/bambu-lab-a1-combo-3d-printer",
        "product_url": "https://www.3idea.in/product-detail/bambu-lab-a1-combo-3d-printer",
    },
    {
        "id": "protomont",
        "name": "Protomont Technologies",
        "kind": "html_meta",
        "url": "https://protomont.com/bambu-lab-a1-combo-3d-printer-high-speed-multicolor/",
        "product_url": "https://protomont.com/bambu-lab-a1-combo-3d-printer-high-speed-multicolor/",
    },
]


def fetch_text(url: str, timeout: int = 15) -> str:
    """Fetch a public URL using a standard User-Agent without bypassing access controls."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "ignore")


def parse_shopify_product(store: dict[str, str]) -> dict[str, Any]:
    """Read price (paise -> INR) and stock from a Shopify /products/<handle>.js endpoint."""
    payload = json.loads(fetch_text(store["url"]))
    price_paise = payload.get("price")
    compare_paise = payload.get("compare_at_price")
    price = round(float(price_paise) / 100.0, 2) if price_paise else None
    compare_at = (
        round(float(compare_paise) / 100.0, 2)
        if compare_paise and float(compare_paise) > 0
        else None
    )
    return {
        "store": store["name"],
        "url": store["product_url"],
        "price_inr": price,
        "mrp_inr": compare_at,
        "in_stock": payload.get("available"),
        "status": "ok" if price is not None else "parse_error",
    }


def parse_html_product(store: dict[str, str]) -> dict[str, Any]:
    """Extract price and stock signal from public OpenGraph / Schema.org HTML."""
    html = fetch_text(store["url"])
    price_match = re.search(
        r'(?:product:price:amount|og:price:amount|"price")\s*["\']?\s*(?:content=|[:=])\s*["\']?([0-9]+(?:\.[0-9]+)?)',
        html,
        re.IGNORECASE,
    )
    price = float(price_match.group(1)) if price_match else None

    avail_meta = re.search(
        r'product:availability["\']\s+content=["\']([^"\']+)["\']',
        html,
        re.IGNORECASE,
    )
    avail_schema = re.search(
        r'"availability"\s*:\s*"https?://schema\.org/(InStock|OutOfStock)"',
        html,
        re.IGNORECASE,
    )
    in_stock: bool | None = None
    if avail_meta:
        val = avail_meta.group(1).strip().lower()
        if "instock" in val or "in stock" in val:
            in_stock = True
        elif "outofstock" in val or "out of stock" in val:
            in_stock = False
    elif avail_schema:
        in_stock = avail_schema.group(1).lower() == "instock"
    else:
        lower_html = html.lower()
        if "out of stock" in lower_html or "sold out" in lower_html:
            in_stock = False
        elif "add to cart" in lower_html or "buy now" in lower_html:
            in_stock = True

    return {
        "store": store["name"],
        "url": store["product_url"],
        "price_inr": price,
        "mrp_inr": None,
        "in_stock": in_stock,
        "status": "ok" if price is not None else "parse_error",
    }


def check_store(store: dict[str, str]) -> dict[str, Any]:
    """Query a single dealer and return normalized pricing or explicit error status."""
    try:
        if store["kind"] == "shopify_js":
            return parse_shopify_product(store)
        return parse_html_product(store)
    except urllib.error.HTTPError as exc:
        return {
            "store": store["name"],
            "url": store["product_url"],
            "price_inr": None,
            "mrp_inr": None,
            "in_stock": None,
            "status": f"http_{exc.code}",
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "store": store["name"],
            "url": store["product_url"],
            "price_inr": None,
            "mrp_inr": None,
            "in_stock": None,
            "status": f"error:{type(exc).__name__}",
        }


def load_config() -> dict[str, Any]:
    """Load tracker configuration with environment variable overrides."""
    cfg: dict[str, Any] = {
        "target_inr": DEFAULT_TARGET_INR,
        "notify_desktop": False,
        "ntfy_topic": "",
    }
    if CONFIG_PATH.exists():
        cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
    if os.environ.get("TARGET_INR"):
        cfg["target_inr"] = float(os.environ["TARGET_INR"])
    if os.environ.get("NTFY_TOPIC"):
        cfg["ntfy_topic"] = os.environ["NTFY_TOPIC"].strip()
    return cfg


def load_history() -> dict[str, Any]:
    """Load persisted tracker history if present."""
    if not HISTORY_PATH.exists():
        return {"target_inr": DEFAULT_TARGET_INR, "checks": []}
    return json.loads(HISTORY_PATH.read_text(encoding="utf-8"))


def last_known_store_state(
    prev_checks: list[dict[str, Any]],
    store_name: str,
) -> tuple[float | None, bool | None]:
    """Return the most recent non-null (price_inr, in_stock) recorded for a store."""
    last_price: float | None = None
    last_stock: bool | None = None
    for chk in reversed(prev_checks):
        for s in chk.get("stores", []):
            if s.get("store") != store_name:
                continue
            if last_price is None and s.get("price_inr") is not None:
                last_price = float(s["price_inr"])
            if last_stock is None and s.get("in_stock") is not None:
                last_stock = bool(s["in_stock"])
            if last_price is not None and last_stock is not None:
                return last_price, last_stock
    return last_price, last_stock


def detect_alerts(
    results: list[dict[str, Any]],
    prev_checks: list[dict[str, Any]],
    target_inr: float,
) -> list[str]:
    """Compare current dealer prices and stock against last known non-null state."""
    alerts: list[str] = []

    for cur in results:
        store_name = cur["store"]
        prev_p, prev_stock = last_known_store_state(prev_checks, store_name)
        cur_p = cur.get("price_inr")
        cur_stock = cur.get("in_stock")

        if cur_p is not None and prev_p is not None and cur_p != prev_p:
            tag = "PRICE_DROP" if cur_p < prev_p else "PRICE_INCREASE"
            alerts.append(
                f"{tag}: {store_name} moved from ₹{prev_p:,.0f} -> ₹{cur_p:,.0f} ({cur['url']})"
            )
        if cur_stock is not None and prev_stock is not None and cur_stock != prev_stock:
            state = "BACK_IN_STOCK" if cur_stock else "OUT_OF_STOCK"
            alerts.append(f"{state}: {store_name} ({cur['url']})")
        if cur_p is not None and cur_p <= target_inr:
            alerts.append(
                f"TARGET_HIT: {store_name} is ₹{cur_p:,.0f} (<= ₹{target_inr:,.0f}) ({cur['url']})"
            )
    return alerts


def dispatch_notifications(
    alerts: list[str],
    timestamp: str,
    config: dict[str, Any],
) -> dict[str, str]:
    """Persist alerts to log and send optional ntfy / desktop notifications."""
    status: dict[str, str] = {}
    if not alerts:
        return status

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    message = "\n".join(alerts)
    with ALERTS_LOG_PATH.open("a", encoding="utf-8") as fh:
        fh.write(f"[{timestamp}]\n{message}\n\n")
    status["alerts_log"] = "written"

    if config.get("notify_desktop") and not os.environ.get("CI") and shutil.which("notify-send"):
        env = os.environ.copy()
        env.setdefault("DBUS_SESSION_BUS_ADDRESS", f"unix:path=/run/user/{os.getuid()}/bus")
        try:
            subprocess.run(
                ["notify-send", "-u", "critical", "Bambu Lab A1 Combo Price Alert", message],
                env=env,
                check=False,
                timeout=5,
            )
            status["desktop"] = "sent"
        except Exception as exc:  # noqa: BLE001
            status["desktop"] = f"error:{type(exc).__name__}"

    ntfy_topic = (config.get("ntfy_topic") or "").strip()
    if ntfy_topic:
        try:
            req = urllib.request.Request(
                f"https://ntfy.sh/{ntfy_topic}",
                data=message.encode("utf-8"),
                headers={
                    "Title": "Bambu Lab A1 Combo Price Alert",
                    "Priority": "high",
                    "User-Agent": USER_AGENT,
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=10):
                pass
            status["ntfy"] = "sent"
        except Exception as exc:  # noqa: BLE001
            status["ntfy"] = f"error:{type(exc).__name__}"

    return status


def main() -> int:
    """Run all dealer checks, persist history, notify on changes, and print JSON."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    config = load_config()
    history = load_history()
    target_inr = float(config.get("target_inr", history.get("target_inr", DEFAULT_TARGET_INR)))
    prev_checks = history.get("checks", [])

    results = [check_store(store) for store in STORES]
    valid = [r for r in results if r["price_inr"] is not None]
    in_stock_valid = [r for r in valid if r.get("in_stock")] or valid
    best = min(in_stock_valid, key=lambda r: r["price_inr"]) if in_stock_valid else None
    best_price = best["price_inr"] if best else None

    now_utc = datetime.now(timezone.utc).isoformat(timespec="seconds")
    alerts = detect_alerts(results, prev_checks, target_inr)
    notify_status = dispatch_notifications(alerts, now_utc, config)

    snapshot = {
        "checked_at_utc": now_utc,
        "best_store": best["store"] if best else None,
        "best_price_inr": best_price,
        "alerts": alerts,
        "notify_status": notify_status,
        "stores": results,
    }

    prev_checks.append(snapshot)
    history["target_inr"] = target_inr
    history["checks"] = prev_checks[-365:]
    HISTORY_PATH.write_text(json.dumps(history, indent=2), encoding="utf-8")

    print(json.dumps(snapshot, indent=2, ensure_ascii=False))
    return 0 if valid else 1


if __name__ == "__main__":
    sys.exit(main())
