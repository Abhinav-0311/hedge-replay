const byId = id => document.getElementById(id);
const form = byId('experiment');
const slider = byId('day');
const pathPicker = byId('path');
const play = byId('play');
const themeButton = byId('theme');
const systemTheme = matchMedia('(prefers-color-scheme: dark)');
const theme = getComputedStyle(document.documentElement);
const color = name => theme.getPropertyValue('--' + name).trim();
const strategies = [
  {name: 'Unhedged', id: 'unhedged', dash: [5, 4]},
  {name: 'Weekly', id: 'weekly', dash: []},
  {name: 'Daily', id: 'daily', dash: []},
  {name: 'Threshold', id: 'threshold', dash: [2, 3]},
];
const rupees = new Intl.NumberFormat('en-IN', {style: 'currency', currency: 'INR'});
const rupeeTicks = new Intl.NumberFormat('en-IN', {
  style: 'currency', currency: 'INR', maximumFractionDigits: 0,
});
const money = n => rupees.format(Math.abs(n) < 0.005 ? 0 : n);
let experiment;
let suite;
let activeScenario = 'calm';
let timer;
const publicDemo = document.documentElement.dataset.mode === 'published';
const scenarioPicker = byId('scenario-picker');
const scenarioNames = {calm: 'Calm', volatile: 'Volatile', jump: 'Jump'};
let themePreference;
try { themePreference = localStorage.getItem('hedge-replay-theme'); } catch {}

function applyTheme(mode) {
  document.documentElement.dataset.theme = mode;
  const dark = mode === 'dark';
  themeButton.setAttribute('aria-pressed', String(dark));
  if (experiment) {
    renderReplay();
    drawDistribution();
  }
}

themeButton.addEventListener('click', () => {
  themePreference = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
  try { localStorage.setItem('hedge-replay-theme', themePreference); } catch {}
  applyTheme(themePreference);
});
systemTheme.addEventListener('change', event => {
  if (themePreference !== 'light' && themePreference !== 'dark') {
    applyTheme(event.matches ? 'dark' : 'light');
  }
});
applyTheme(document.documentElement.dataset.theme);

function canvasFrame(id) {
  const canvas = byId(id);
  const {width, height} = canvas.getBoundingClientRect();
  if (!width || !height) return;
  const scale = window.devicePixelRatio || 1;
  canvas.width = Math.round(width * scale);
  canvas.height = Math.round(height * scale);
  const ctx = canvas.getContext('2d');
  ctx.scale(scale, scale);
  ctx.font = '12px "Segoe UI", system-ui, sans-serif';
  return {ctx, left: 60, right: width - 10, top: 10, bottom: height - 24};
}

function line(ctx, x1, y1, x2, y2, color) {
  ctx.strokeStyle = color;
  ctx.beginPath();
  ctx.moveTo(x1, y1);
  ctx.lineTo(x2, y2);
  ctx.stroke();
}

function axes(frame, min, max, label) {
  const {ctx, left, right, top, bottom} = frame;
  const y = value => bottom - (value - min) / (max - min) * (bottom - top);
  ctx.textAlign = 'right';
  ctx.fillStyle = color('plot-muted');
  for (let index = 0; index <= 3; index++) {
    const value = min + (max - min) * index / 3;
    line(ctx, left, y(value), right, y(value), color('plot-grid'));
    ctx.fillText(label(value), left - 7, y(value) + 4);
  }
  return y;
}

function timeline(id, series, selected, reference, markers = [], eventDay = null) {
  const frame = canvasFrame(id);
  if (!frame) return;
  const {ctx, left, right, top, bottom} = frame;
  const values = series.flatMap(item => item.values).concat(reference);
  const low = Math.min(...values);
  const high = Math.max(...values);
  const pad = Math.max((high - low) * 0.08, 0.25);
  const days = series[0].values.length - 1;
  const x = day => left + day / days * (right - left);
  const y = axes(frame, low - pad, high + pad, value => rupeeTicks.format(value));
  ctx.setLineDash([3, 4]);
  line(ctx, left, y(reference), right, y(reference), color('plot-reference'));
  if (eventDay !== null) line(ctx, x(eventDay), top, x(eventDay), bottom, color('daily'));
  ctx.setLineDash([]);
  line(ctx, x(selected), top, x(selected), bottom, color('plot-reference'));
  for (const item of series) {
    ctx.strokeStyle = item.color;
    ctx.lineWidth = 1.7;
    ctx.setLineDash(item.dash);
    ctx.beginPath();
    item.values.forEach((value, index) => {
      if (index === 0) ctx.moveTo(x(index), y(value));
      else ctx.lineTo(x(index), y(value));
    });
    ctx.stroke();
    ctx.fillStyle = item.color;
    ctx.beginPath();
    ctx.arc(x(selected), y(item.values[selected]), 3, 0, 2 * Math.PI);
    ctx.fill();
  }
  ctx.setLineDash([]);
  ctx.fillStyle = color('weekly');
  for (const day of markers) {
    ctx.fillRect(x(day) - 1.5, y(series[0].values[day]) - 1.5, 3, 3);
  }
  ctx.fillStyle = color('plot-muted');
  ctx.textAlign = 'left';
  ctx.fillText('Day 0', left, bottom + 17);
  ctx.textAlign = 'right';
  ctx.fillText('Day ' + days, right, bottom + 17);
}

function drawDistribution() {
  const frame = canvasFrame('distribution');
  if (!frame) return;
  const {ctx, left, right, bottom} = frame;
  const all = strategies.flatMap(strategy => experiment.strategies[strategy.id].outcomes);
  const low = Math.min(0, ...all);
  const high = Math.max(0.01, ...all);
  const binCount = 30;
  const section = (right - left) / binCount;
  const bins = strategies.map(strategy => {
    const counts = Array(binCount).fill(0);
    for (const value of experiment.strategies[strategy.id].outcomes) {
      counts[Math.min(binCount - 1, Math.floor(binCount * (value - low) / (high - low)))]++;
    }
    return counts;
  });
  const upper = Math.ceil(Math.max(...bins.flat()) / 3) * 3;
  const y = axes(frame, 0, upper, value => value.toFixed(0));
  const barWidth = section / strategies.length;
  bins.forEach((counts, index) => {
    ctx.fillStyle = color(strategies[index].id);
    counts.forEach((count, bin) => {
      ctx.fillRect(left + section * bin + barWidth * index, y(count), barWidth - 0.35, bottom - y(count));
    });
  });
  const zero = left - low / (high - low) * (right - left);
  line(ctx, zero, frame.top, zero, bottom, color('plot-reference'));
  ctx.fillStyle = color('plot-muted');
  ctx.textAlign = 'left';
  ctx.fillText(money(low), left, bottom + 17);
  ctx.textAlign = 'right';
  ctx.fillText(money(high), right, bottom + 17);
}

function strategyRow(strategy, values) {
  return '<tr><th scope="row"><span class="dot ' + strategy.id +
    '"></span>' + strategy.name + '</th>' + values.map(value => '<td>' + value + '</td>').join('') + '</tr>';
}

function renderReplay() {
  if (!experiment) return;
  const day = Number(slider.value);
  slider.setAttribute('aria-valuetext', 'Trading day ' + day);
  const path = experiment.replays[Number(pathPicker.value)];
  const strike = experiment.settings.strike;
  byId('spot-now').textContent = money(path.spot[day]) + ' · ' + money(strike) + ' strike';
  byId('day-now').textContent = 'Day ' + day + ' / ' + experiment.settings.days;
  timeline('stock', [{values: path.spot, color: color('plot-ink'), dash: []}], day, strike,
    path.strategies.weekly.flatMap((row, index) => row.trade !== 0 ? [index] : []), experiment.event_day);
  timeline('pnl', strategies.map(strategy => ({
    ...strategy, color: color(strategy.id), values: path.strategies[strategy.id].map(row => row.pnl),
  })), day, 0, [], experiment.event_day);
  byId('ledger-caption').textContent = 'Trades on day ' + day;
  byId('ledger').innerHTML = strategies.map(strategy => {
    const row = path.strategies[strategy.id][day];
    const trade = row.trade === 0 ? '—' : (row.trade > 0 ? 'Buy ' : 'Sell ') + Math.abs(row.trade).toFixed(4);
    return strategyRow(strategy, [trade, row.shares.toFixed(4), money(row.fee), money(row.pnl)]);
  }).join('');
  const option = path.strategies.unhedged[day].option;
  byId('settlement').textContent = day === experiment.settings.days
    ? 'At expiry, the option pays out ' + money(option) + ' and any remaining shares are sold.'
    : 'Estimated option liability ' + money(option) + '. Markers on the stock chart show weekly trades.';
  const threshold = path.strategies.threshold[day];
  const limit = suite.delta_threshold.toFixed(2);
  const trade = Math.abs(threshold.trade).toFixed(4);
  const shares = 'Held ' + threshold.previous_shares.toFixed(4) + ' shares. Target ' +
    threshold.target_shares.toFixed(4) + '. Gap ' + threshold.gap.toFixed(6) + '. ';
  const result = {
    rebalance: shares + 'Met the ' + limit + ' minimum. ' + (threshold.trade > 0 ? 'Bought ' : 'Sold ') + trade + ' shares.',
    skip: shares + 'Below the ' + limit + ' minimum. Position held.',
    liquidate: 'At expiry, sold the remaining ' + trade + ' shares. The threshold does not apply at settlement.',
    settled: 'At expiry, there were no remaining shares to sell.',
  };
  byId('threshold-decision').textContent = result[threshold.decision];
  const event = activeScenario === 'volatile' ? 'Path volatility doubles' : 'Price jumps 20%';
  const context = [activeScenario === 'calm' ? 'Constant volatility' : event + ' on day ' + experiment.event_day];
  if (path.worst_for.length) {
    context.push('Worst final P&L: ' + path.worst_for.map(name =>
      name + ' ' + money(path.strategies[name].at(-1).pnl)).join(', '));
  }
  byId('replay-context').textContent = context.join(' · ');
}

function stop() {
  clearInterval(timer);
  timer = undefined;
  play.textContent = 'Play';
}

play.addEventListener('click', () => {
  if (timer) return stop();
  if (slider.value === slider.max) slider.value = 0;
  renderReplay();
  play.textContent = 'Pause';
  timer = setInterval(() => {
    slider.value = Number(slider.value) + 1;
    renderReplay();
    if (slider.value === slider.max) stop();
  }, 135);
});
slider.addEventListener('input', () => { stop(); renderReplay(); });
pathPicker.addEventListener('change', () => { stop(); renderReplay(); });
new ResizeObserver(() => {
  if (!experiment) return;
  renderReplay();
  drawDistribution();
}).observe(byId('results'));

byId('download').addEventListener('click', () => {
  const rows = [['path', ...strategies.map(strategy => strategy.id + '_pnl_inr')].join(',')];
  experiment.strategies.unhedged.outcomes.forEach((_, index) => {
    rows.push([index + 1, ...strategies.map(strategy => experiment.strategies[strategy.id].outcomes[index])].join(','));
  });
  const url = URL.createObjectURL(new Blob([rows.join('\r\n')], {type: 'text/csv'}));
  const link = document.createElement('a');
  link.href = url;
  link.download = 'hedge-replay-' + activeScenario + '-seed-' + experiment.settings.seed + '.csv';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

function showScenario(name, worstStrategy) {
  stop();
  activeScenario = name;
  scenarioPicker.value = name;
  const data = suite.scenarios[name];
  experiment = data;
  slider.max = data.settings.days;
  slider.value = worstStrategy ? data.event_day ?? data.settings.days : 0;
  pathPicker.replaceChildren(...data.replays.map((path, index) =>
    new Option('Path ' + (path.path_index + 1) + (path.worst_for.length ? ' · worst ' + path.worst_for.join('/') : ''), index),
  ));
  if (worstStrategy) {
    const index = data.replays.findIndex(path => path.path_index === data.strategies[worstStrategy].worst_path);
    pathPicker.value = String(index);
  }
  byId('scenario').textContent = data.settings.paths.toLocaleString() +
    ' paths · ' + money(data.premium) + ' starting premium · ' + data.settings.fee_bps + ' bps per trade';
  byId('summary').innerHTML = strategies.map(strategy => {
    const row = data.strategies[strategy.id];
    return strategyRow(strategy, [money(row.mean), money(row.tail_mean), money(row.mean_fees),
      row.mean_trades.toFixed(1)]);
  }).join('');
  const daily = data.strategies.daily;
  const threshold = data.strategies.threshold;
  const tailDifference = threshold.tail_mean - daily.tail_mean;
  const feeDifference = threshold.mean_fees - daily.mean_fees;
  const compare = value => Math.abs(value) < 0.005 ? 'unchanged' :
    money(Math.abs(value)) + (value > 0 ? ' higher' : ' lower');
  byId('finding').textContent = 'Threshold vs. daily: average P&L in the worst 5% was ' +
    compare(tailDifference) + ' and the average fee was ' + compare(feeDifference) + '.';
  renderReplay();
  drawDistribution();
}

function show(data) {
  suite = data;
  byId('stress-rows').innerHTML = Object.entries(scenarioNames).map(([id, title]) => {
    const summary = data.scenarios[id].strategies;
    return '<tr><th scope="row">' + title + '</th>' + strategies.map(strategy => {
      const tail = money(summary[strategy.id].tail_mean);
      const fee = money(summary[strategy.id].mean_fees);
      return '<td><button type="button" class="stress-cell" data-scenario="' + id + '" data-strategy="' + strategy.id +
        '" aria-label="Replay worst ' + title + ' path for ' + strategy.name +
        '. Worst 5% average ' + tail + '. Mean fee ' + fee + '">' +
        '<strong>' + tail + '</strong><small>Fee ' + fee + '</small></button></td>';
    }).join('') + '</tr>';
  }).join('');
  byId('empty').hidden = true;
  byId('results').hidden = false;
  showScenario(activeScenario);
}

scenarioPicker.addEventListener('change', () => showScenario(scenarioPicker.value));
byId('stress-rows').addEventListener('click', event => {
  const cell = event.target.closest('button[data-scenario]');
  if (!cell) return;
  showScenario(cell.dataset.scenario, cell.dataset.strategy);
  byId('replay-title').focus();
});

form.addEventListener('submit', async event => {
  event.preventDefault();
  stop();
  const status = byId('status');
  const button = byId('run');
  const settings = Object.fromEntries([...new FormData(form)].map(([key, value]) => [key, Number(value)]));
  settings.volatility /= 100;
  button.disabled = true;
  status.dataset.error = 'false';
  status.textContent = 'Running simulation…';
  try {
    const response = await fetch('/api/stress', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(settings),
    });
    if (!response.ok) throw new Error('Experiment failed');
    show(await response.json());
    status.textContent = 'Results use seed ' + experiment.settings.seed + '.';
  } catch {
    status.dataset.error = 'true';
    status.textContent = experiment ? 'Simulation failed. Previous results are still shown.' : 'Simulation failed. Try again.';
  } finally {
    button.disabled = false;
  }
});

const demoFee = byId('demo-fee');
async function loadPublishedRun() {
  const status = byId('demo-status');
  demoFee.disabled = true;
  status.textContent = 'Loading published run…';
  try {
    const response = await fetch('/runs/fee-' + demoFee.value + '.bin');
    if (!response.ok || !response.body) throw new Error('Published run unavailable');
    const unpacked = response.body.pipeThrough(new DecompressionStream('gzip'));
    show(await new Response(unpacked).json());
    status.textContent = 'Published run · seed ' + experiment.settings.seed;
  } catch {
    status.textContent = suite ? 'Could not load this run. Previous results are still shown.' : 'Could not load the published run.';
  } finally {
    demoFee.disabled = false;
  }
}

if (publicDemo) {
  form.hidden = true;
  byId('demo-controls').hidden = false;
  byId('benchmark-download').hidden = false;
  demoFee.addEventListener('change', loadPublishedRun);
  loadPublishedRun();
} else {
  form.requestSubmit();
}
