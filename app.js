const INR = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
});

function formatIST(isoString) {
  if (!isoString) return "—";
  const d = new Date(isoString);
  if (Number.isNaN(d.getTime())) return isoString;
  return d.toLocaleString("en-IN", {
    timeZone: "Asia/Kolkata",
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    hour12: true,
  });
}

function stockBadge(inStock, status) {
  if (inStock === true) return { cls: "in", label: "In Stock" };
  if (inStock === false) return { cls: "out", label: "Out of Stock" };
  return { cls: "unk", label: status || "Unknown" };
}

function renderDealers(latest) {
  const grid = document.getElementById("dealerGrid");
  grid.innerHTML = "";
  const stores = latest?.stores || [];

  stores.forEach((s) => {
    const badge = stockBadge(s.in_stock, s.status);
    const isBest =
      s.in_stock === true &&
      s.store === latest.best_store &&
      s.price_inr != null;

    const card = document.createElement("article");
    card.className = `dealer-card${isBest ? " best" : ""}`;

    const mrpHtml =
      s.mrp_inr && s.price_inr && s.mrp_inr > s.price_inr
        ? `<div class="dealer-mrp"><s>${INR.format(s.mrp_inr)}</s> (${Math.round(
            ((s.mrp_inr - s.price_inr) / s.mrp_inr) * 100
          )}% off MRP)</div>`
        : `<div class="dealer-mrp">${isBest ? "Lowest in-stock price" : "Authorized dealer"}</div>`;

    card.innerHTML = `
      <div>
        <div class="dealer-top">
          <span class="dealer-name">${s.store}</span>
          <span class="badge ${badge.cls}">${badge.label}</span>
        </div>
        <div class="dealer-price">${s.price_inr != null ? INR.format(s.price_inr) : "Unavailable"}</div>
        ${mrpHtml}
      </div>
      <a class="dealer-link" href="${s.url}" target="_blank" rel="noopener noreferrer">Open Store →</a>
    `;
    grid.appendChild(card);
  });
}

function renderChart(checks, targetInr) {
  const wrap = document.getElementById("chartWrap");
  const points = checks
    .map((c, idx) => ({
      idx,
      time: formatIST(c.checked_at_utc),
      price: c.best_price_inr,
    }))
    .filter((p) => p.price != null);

  if (!points.length) {
    wrap.innerHTML = `<p class="muted">No numeric price history recorded yet.</p>`;
    return;
  }

  const prices = points.map((p) => p.price).concat([targetInr]);
  const minP = Math.floor((Math.min(...prices) - 1500) / 1000) * 1000;
  const maxP = Math.ceil((Math.max(...prices) + 1500) / 1000) * 1000;
  const w = 620;
  const h = 210;
  const padL = 62;
  const padR = 16;
  const padT = 18;
  const padB = 28;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;

  const yFor = (val) =>
    padT + plotH - ((val - minP) / Math.max(1, maxP - minP)) * plotH;
  const xFor = (i) =>
    points.length === 1
      ? padL + plotW / 2
      : padL + (i / (points.length - 1)) * plotW;

  const polyPts = points
    .map((p, i) => `${xFor(i).toFixed(1)},${yFor(p.price).toFixed(1)}`)
    .join(" ");
  const targetY = yFor(targetInr).toFixed(1);

  const circles = points
    .map(
      (p, i) =>
        `<circle cx="${xFor(i).toFixed(1)}" cy="${yFor(p.price).toFixed(
          1
        )}" r="4" fill="#e85d2a"><title>${p.time}: ${INR.format(
          p.price
        )}</title></circle>`
    )
    .join("");

  wrap.innerHTML = `
    <svg viewBox="0 0 ${w} ${h}" width="100%" height="210" role="img" aria-label="Price trend chart">
      <line x1="${padL}" y1="${padT}" x2="${padL}" y2="${h - padB}" stroke="#cbd5e1" />
      <line x1="${padL}" y1="${h - padB}" x2="${w - padR}" y2="${h - padB}" stroke="#cbd5e1" />
      <line x1="${padL}" y1="${targetY}" x2="${w - padR}" y2="${targetY}" stroke="#15803d" stroke-dasharray="5 4" stroke-width="1.5" />
      <text x="${padL - 6}" y="${Number(targetY) + 4}" text-anchor="end" font-size="10" fill="#15803d" font-weight="700">${INR.format(targetInr)}</text>
      <text x="${padL - 6}" y="${padT + 8}" text-anchor="end" font-size="10" fill="#57606a">${INR.format(maxP)}</text>
      <text x="${padL - 6}" y="${h - padB}" text-anchor="end" font-size="10" fill="#57606a">${INR.format(minP)}</text>
      ${
        points.length > 1
          ? `<polyline fill="none" stroke="#e85d2a" stroke-width="2.5" points="${polyPts}" />`
          : ""
      }
      ${circles}
      <text x="${padL}" y="${h - 8}" font-size="10" fill="#57606a">${points[0].time}</text>
      <text x="${w - padR}" y="${h - 8}" text-anchor="end" font-size="10" fill="#57606a">${points[points.length - 1].time}</text>
    </svg>
  `;
}

function renderAlerts(alertsLogText, checks) {
  const wrap = document.getElementById("alertsWrap");
  const blocks = [];

  if (alertsLogText && alertsLogText.trim()) {
    const rawEntries = alertsLogText.trim().split(/\n\s*\n/).reverse();
    rawEntries.slice(0, 12).forEach((entry) => {
      const lines = entry.split("\n");
      const ts = lines[0].replace(/^\[|\]$/g, "");
      const body = lines.slice(1).join("<br>");
      blocks.push(`
        <div class="alert-item">
          <div class="alert-time">${formatIST(ts)}</div>
          <div>${body}</div>
        </div>
      `);
    });
  } else {
    checks
      .slice()
      .reverse()
      .forEach((c) => {
        (c.alerts || []).forEach((a) => {
          blocks.push(`
            <div class="alert-item">
              <div class="alert-time">${formatIST(c.checked_at_utc)}</div>
              <div>${a}</div>
            </div>
          `);
        });
      });
  }

  wrap.innerHTML =
    blocks.length > 0
      ? blocks.join("")
      : `<p class="muted">No price or stock changes logged yet. Any drop, spike, or stock shift will appear here.</p>`;
}

function renderHistoryTable(checks) {
  const body = document.getElementById("historyBody");
  body.innerHTML = "";
  const storeOrder = [
    "Robocraze",
    "Ideal 3D",
    "3idea Technology",
    "Protomont Technologies",
  ];

  checks
    .slice(-10)
    .reverse()
    .forEach((chk) => {
      const byName = Object.fromEntries(
        (chk.stores || []).map((s) => [s.store, s])
      );
      const cells = storeOrder
        .map((name) => {
          const s = byName[name];
          if (!s || s.price_inr == null) return `<td>—</td>`;
          const tag = s.in_stock === false ? " (OOS)" : "";
          return `<td>${INR.format(s.price_inr)}${tag}</td>`;
        })
        .join("");

      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td>${formatIST(chk.checked_at_utc)}</td>
        <td><strong>${
          chk.best_price_inr != null ? INR.format(chk.best_price_inr) : "—"
        }</strong> (${chk.best_store || "—"})</td>
        ${cells}
      `;
      body.appendChild(tr);
    });
}

async function loadDashboard() {
  const statusBadge = document.getElementById("statusBadge");
  statusBadge.textContent = "Refreshing…";
  const cacheBust = `?t=${Date.now()}`;

  try {
    const [histResp, alertsResp] = await Promise.all([
      fetch(`./data/price_history.json${cacheBust}`),
      fetch(`./data/alerts.log${cacheBust}`).catch(() => null),
    ]);

    if (!histResp.ok) throw new Error(`HTTP ${histResp.status}`);
    const history = await histResp.json();
    const alertsText = alertsResp && alertsResp.ok ? await alertsResp.text() : "";

    const checks = history.checks || [];
    const latest = checks[checks.length - 1] || null;
    const targetInr = history.target_inr || 42000;

    document.getElementById("kpiTargetPrice").textContent = INR.format(targetInr);
    document.getElementById("kpiCheckCount").textContent = `${checks.length} logged checks`;

    if (latest) {
      const bestPrice = latest.best_price_inr;
      document.getElementById("kpiBestPrice").textContent =
        bestPrice != null ? INR.format(bestPrice) : "—";
      document.getElementById("kpiBestStore").textContent = latest.best_store
        ? `At ${latest.best_store}`
        : "No in-stock store";

      if (bestPrice != null) {
        const diff = bestPrice - targetInr;
        document.getElementById("kpiTargetGap").textContent =
          diff <= 0
            ? "Target reached! Ready to buy"
            : `${INR.format(diff)} above target`;
      }

      const inStockCount = (latest.stores || []).filter(
        (s) => s.in_stock === true
      ).length;
      document.getElementById("kpiStockCount").textContent = `${inStockCount} / ${
        (latest.stores || []).length
      }`;
      document.getElementById("kpiLastChecked").textContent = formatIST(
        latest.checked_at_utc
      );

      renderDealers(latest);
      renderChart(checks, targetInr);
      renderAlerts(alertsText, checks);
      renderHistoryTable(checks);
      statusBadge.textContent = "Live data loaded";
    } else {
      statusBadge.textContent = "No checks yet";
    }
  } catch (err) {
    statusBadge.textContent = `Load error: ${err.message}`;
  }
}

document.getElementById("refreshBtn").addEventListener("click", loadDashboard);
loadDashboard();
