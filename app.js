let SNAPSHOT_LOTS = [];
async function ensureLots() {
  if (!SNAPSHOT_LOTS.length) {
    const r = await fetch("./data/inventory-expiry.json");
    SNAPSHOT_LOTS = await r.json();
  }
  return SNAPSHOT_LOTS;
}
function evalFefo(lots, sku, loc, asOf, minDays) {
  const ref = new Date(asOf + "T00:00:00Z");
  if (Number.isNaN(ref.getTime())) return {error: "invalid_parameters", message: "asOf must be YYYY-MM-DD"};
  const md = Math.max(0, Math.min(365, parseInt(minDays || "21", 10) || 0));
  const cutoff = new Date(ref.getTime() + (md + 1) * 86400000).toISOString().slice(0, 10);
  const eligible = lots
    .filter(l => l.productId === sku && l.locationId === loc && l.quantity > 0 && l.expirationDate >= cutoff)
    .sort((a, b) => a.expirationDate.localeCompare(b.expirationDate) || a.lotId.localeCompare(b.lotId));
  if (!eligible.length) return {error: "no_eligible_lot", message: "No in-stock lot remains sellable beyond the requested window"};
  const hit = eligible[0];
  return {
    sku, location: loc, asOf, lotId: hit.lotId, expiresAt: hit.expirationDate + " 00:00:00",
    quantity: hit.quantity, unit: hit.unit, minDays: md,
    rule: `FEFO: positive stock, unexpired, and sellable beyond asOf + ${md} days`,
    mode: "read-only SCO snapshot replay"
  };
}
const money = value => '$' + Math.round(value || 0).toLocaleString();
const units = value => Math.round(value || 0).toLocaleString();
const esc = value => String(value ?? '').replace(/[&<>'"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[c]));

function metric(label, value, cls='') {
  return `<div class="metric ${cls}"><span>${esc(label)}</span><b>${esc(value)}</b></div>`;
}

function table(headers, rows) {
  return `<thead><tr>${headers.map(h => `<th>${esc(h)}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody>`;
}

async function load() {
  const status = document.querySelector('#status');
  try {
    const response = await fetch('./data/monday.json');
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || data.error || response.statusText);
    render(data);
    status.textContent = `Generated ${new Date(data.generatedAt).toLocaleString()} · scenario data as of ${data.scenarioAsOf}${data.staleBecause ? ' · showing cached data because IRIS refresh failed' : ''}`;
    status.classList.remove('error');
  } catch (error) {
    status.textContent = `SCO data is not available yet: ${error.message}. If installation is still running, refresh in a minute.`;
    status.classList.add('error');
  }
}

function renderApprovals(desk) {
  const panel = document.querySelector('#approval');
  const scenarios = desk?.approvalScenarios || [];
  panel.hidden = !scenarios.length;
  if (panel.hidden) return;

  const select = document.querySelector('#rule');
  const previous = select.value;
  select.replaceChildren(...scenarios.map(row => new Option(row.id + ' · ' + row.basket, row.id)));
  if (scenarios.some(row => row.id === previous)) select.value = previous;

  select.onchange = () => {
    const row = scenarios[select.selectedIndex];
    const baseline = desk.summary;
    const difference = Math.round((row.unpackedValue - baseline.stillBlockedRevenue) * 100) / 100;
    const extra = row.forecastShort - baseline.forecastBasketsUnpacked;
    const value = Math.abs(difference).toLocaleString('en-US', {style: 'currency', currency: 'USD'});
    const impact = document.querySelector('#rule-impact');
    impact.textContent = difference === 0 ? 'Same packable value' :
      value + (difference > 0 ? ' less' : ' more') + ' packable value';
    impact.className = difference > 0 ? 'loss' : difference < 0 ? 'gain' : '';
    document.querySelector('#rule-detail').textContent =
      `Decline ${row.substitute} in place of ${row.original}. All other swaps stay available.`;
    const change = extra === 0 ? 'Same forecast shortage' :
      units(Math.abs(extra)) + (extra > 0 ? ' more' : ' fewer') + ' forecast baskets short';
    document.querySelector('#rule-counts').textContent =
      `${change} vs. all approvals · ${row.storeLinesReady} of ${baseline.storeOrderLines} store lines ready`;
  };
  select.onchange();
}

function render(data) {
  renderApprovals(data.swapDesk);
  document.querySelector('#top-action').textContent = data.actions[0]?.title || 'No urgent action found';
  const h = data.headline;
  document.querySelector('#metrics').innerHTML = [
    metric('Open order revenue', money(h.openRevenue), 'blue'),
    metric('Open sales orders', units(h.openOrders)),
    metric('Blocked ingredients', units(h.componentShortages), 'red'),
    metric('Expired + critical units', units(h.criticalUnits), 'amber'),
    metric('Supplier value at risk', money(h.supplierRiskValue), 'red'),
    metric('Soft units in humidity risk', units(h.softUnitsAtHumidityRisk), 'amber'),
  ].join('');

  document.querySelector('#actions').innerHTML = data.actions.map((action, index) => `
    <article class="action">
      <div class="action-top"><span class="badge ${esc(action.type)}">${esc(action.type)}</span><span class="rank">priority ${esc(action.priority)} · #${index + 1}</span></div>
      <h3>${esc(action.title)}</h3>
      <p class="impact">${esc(action.impact)}</p>
      <p class="owner">Owner: ${esc(action.owner)}</p>
      <ul>${action.evidence.map(item => `<li>${esc(item)}</li>`).join('')}</ul>
      <div class="next">${esc(action.nextStep)}</div>
    </article>`).join('');

  document.querySelector('#supplier-table').innerHTML = table(
    ['Supplier', 'Requested OTIF', 'Committed OTIF', 'Late / incomplete', 'Value at risk'],
    data.suppliers.map(row => `<tr><td><strong>${esc(row.supplierName)}</strong><br><small>${esc(row.supplierId)}</small></td><td>${esc(row.requestedOnTimePercent ?? '—')}%<br><small>${row.requestedOnTime}/${row.requestedDue}</small></td><td>${esc(row.committedOnTimePercent ?? '—')}%<br><small>${row.committedOnTime}/${row.committedDue}</small></td><td>${row.lateOrders} / ${row.incompleteOrders}</td><td>${money(row.openRiskValue)}</td></tr>`)
  );

  const buckets = data.expiry.buckets;
  const total = Math.max(1, buckets.expired + buckets.within21Days + buckets.days22To45 + buckets.healthy);
  const barSpec = [
    ['Expired', buckets.expired, 'var(--red)'],
    ['≤ 21 days', buckets.within21Days, 'var(--amber)'],
    ['22–45 days', buckets.days22To45, 'var(--blue)'],
    ['Healthy', buckets.healthy, 'var(--green)'],
  ];
  document.querySelector('#expiry-bars').innerHTML = barSpec.map(([label, value, color]) => `<div class="bar-row"><span>${label}</span><div class="bar"><i style="width:${Math.max(1, 100 * value / total)}%;background:${color}"></i></div><strong>${units(value)}</strong></div>`).join('');
  document.querySelector('#expiry-table').innerHTML = table(
    ['Ingredient', 'Expired', '≤21d', '22–45d', 'Total'],
    data.expiry.products.slice(0, 8).map(row => `<tr><td><strong>${esc(row.name)}</strong><br><small>${esc(row.sku)}</small></td><td>${units(row.expired)}</td><td>${units(row.within21Days)}</td><td>${units(row.days22To45)}</td><td>${units(row.total)}</td></tr>`)
  );

  document.querySelector('#shortage-table').innerHTML = table(
    ['Ingredient', 'Shortfall', 'Usable / required', 'Orders', 'Revenue exposure'],
    data.demand.shortages.slice(0, 10).map(row => `<tr><td><strong>${esc(row.name)}</strong><br><small>${esc(row.sku)}</small></td><td>${units(row.shortUnits)}</td><td>${units(row.usableUnits)} / ${units(row.requiredUnits)}</td><td>${units(row.affectedOrders)}</td><td>${money(row.revenueAtStake)}</td></tr>`)
  );

  const swap = data.swapDesk;
  if (swap) {
    const cmp = swap.comparison;
    document.querySelector('#swap-metrics').innerHTML = [
      metric('Store order lines packable', `${units(swap.summary.storeOrderLinesPackable)} of ${units(swap.summary.storeOrderLines)}`),
      metric('Forecast baskets short, no swaps', units(cmp.forecastBasketsUnpackedWithoutSwaps), 'red'),
      metric('Forecast baskets short, with swaps', units(cmp.forecastBasketsUnpackedWithSwaps), 'amber'),
      metric('Net revenue protected', money(cmp.netRevenueProtected), 'blue'),
      metric('Units saved from aging out', units(cmp.agedOutUnitsWithoutSwaps - cmp.agedOutUnitsWithSwaps)),
    ].join('');
    document.querySelector('#swap-table').innerHTML = table(
      ['Basket', 'Swap', 'Lines', 'Baskets', 'First pack', 'Revenue', 'Soonest lots used'],
      swap.cards.map(card => `<tr><td><strong>${esc(card.productName)}</strong><br><small>${esc(card.product)}</small></td><td>${card.swaps.map(s => `${esc(s.withName)} ×${esc(s.unitsPerBasket)}<br><small>instead of ${esc(s.replaceName)}</small>`).join('<br>')}</td><td>${units(card.lines)}</td><td>${units(card.baskets)}</td><td>${esc(card.firstShip)}</td><td>${money(card.revenue)}</td><td>${card.lots.slice(0, 2).map(l => `<small>${esc(String(l.lotId).slice(0, 12))} · ${esc(l.expiresAt)}</small>`).join('<br>')}</td></tr>`)
    );
    const slip = Object.entries(swap.supplierSlipDays).map(([k, v]) => `${k} +${v}d`).join(', ');
    document.querySelector('#swap-note').textContent = `Inbound purchase orders are planned at their requested date plus each supplier's own 80th percentile slip (${slip}). Swap revenue per row can overlap with stock later baskets needed, so the net figure compares the whole plan with and without swaps.`;
  }

  const issues = data.humidity.openIssues;
  document.querySelector('#humidity').innerHTML = issues.length ? issues.map(issue => `<div class="issue"><strong>${esc(issue.uid)}</strong><br>${esc(issue.description)}<br><small>Window: ${esc((issue.window || []).join(' → '))}<br>Peak outdoor RH: ${esc(issue.peakOutdoorRelativeHumidityPct)}%</small></div>`).join('') : '<p>No open humidity issue is registered.</p>';
  document.querySelector('#native-proof').innerHTML = `
    <strong>Native SCO evidence &amp; judge links</strong><br>
    DeepSee cubes: <code>${esc(data.nativeProof.cube)}</code>, <code>GiftlineWarehouseHumidity</code><br>
    Business KPIs: <code>${data.nativeProof.businessKpis.map(esc).join('</code>, <code>')}</code><br>
    IRIS REST inventory API: <code>${esc(data.nativeProof.restApi)}</code><br>
    Exported API definition (DPI-I-767) · <a href="./data/openapi.json" target="_blank" rel="noreferrer">openapi.json</a><br>
    Power BI feeds: <code>/api/bi/suppliers</code>, <code>purchase-orders</code>, <code>swap-desk</code>, <code>inventory-expiry</code>, <code>humidity</code> (<code>bi/powerbi/GiftlineCommand.pbip</code>)<br>
    Issue category: <code>${esc(data.nativeProof.issueCategory)}</code>`;
}

document.querySelector('#lot-form').addEventListener('submit', async event => {
  event.preventDefault();
  const params = new URLSearchParams(new FormData(event.target));
  const target = document.querySelector('#lot-result');
  target.textContent = 'Checking SCO inventory…';
  try {
    const lots = await ensureLots();
    const payload = evalFefo(lots, params.get('sku'), params.get('location'), params.get('asOf'), params.get('minDays'));
    target.textContent = JSON.stringify(payload, null, 2);
  } catch (error) {
    target.textContent = 'Lookup failed: ' + error.message;
  }
});

load();
document.querySelector('#lot-form').requestSubmit();
// Static read-only snapshot; no polling needed.
