# Bambu Lab A1 Combo — India Price & Stock Tracker

Automated 24/7 price and stock tracker for the **Bambu Lab A1 Combo (w/ AMS Lite)** across authorized Indian dealers, powered by **GitHub Actions** + **GitHub Pages** (zero server cost, no AI agent or local PC required).

## Tracked Dealers
- **Robocraze** (`shopify_js`)
- **Ideal 3D** (`shopify_js`)
- **3idea Technology** (`html_meta`)
- **Protomont Technologies** (`html_meta`)

## How It Works
1. `.github/workflows/track-price.yml` runs `scripts/track_a1_combo.py` every **2 hours** (`0 */2 * * *`).
2. Every run updates `data/price_history.json` and logs any price or stock changes (`PRICE_DROP`, `PRICE_INCREASE`, `OUT_OF_STOCK`, `BACK_IN_STOCK`, `TARGET_HIT <= ₹42,000`) to `data/alerts.log`.
3. Changes are committed automatically back to `main`, updating the static dashboard (`index.html`).

## Enable 24/7 Phone Push Notifications (Optional, Free)
1. Install the free **ntfy** app on Android/iOS and subscribe to a private topic name (e.g. `my-a1-combo-alerts-9281`).
2. In this GitHub repository, go to **Settings → Secrets and variables → Actions → New repository secret**.
3. Create secret `NTFY_TOPIC` with your private topic string.
4. GitHub Actions will push instant mobile notifications whenever any dealer changes price or stock.

## Local Run
```bash
python3 scripts/track_a1_combo.py
python3 -m http.server 8000
```
