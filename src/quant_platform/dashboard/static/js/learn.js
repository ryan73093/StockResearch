// 每日財經課 (2026-11-30): draws one lesson's Markdown with its special blocks — charts (line, bar, pie, candle with
// moving averages and indicator panels computed here), flows, quizzes and the > [!TIP] boxes. Format: learning/FORMAT.md.
(() => {
  'use strict';
  const NS = 'http://www.w3.org/2000/svg';
  const CALLOUTS = {
    TIP: ['💡', '小提醒'], EXAMPLE: ['📌', '舉個例子'], WARNING: ['⚠️', '常見陷阱'], STORY: ['📖', '小故事'], MATH: ['🧮', '算一算'],
  };
  const fmt = (value, digits) => {
    if (value === null || value === undefined || Number.isNaN(value)) return '—';
    if (Math.abs(value) < 1e-9) value = 0;              // never "-0" on an axis
    const abs = Math.abs(value);
    const d = digits !== undefined ? digits : (abs >= 1000 ? 0 : abs >= 100 ? 1 : abs >= 1 ? 2 : 3);
    return Number(value).toLocaleString('zh-TW', { maximumFractionDigits: d });
  };
  const el = (tag, attrs = {}, text) => {
    const node = document.createElementNS(NS, tag);
    Object.entries(attrs).forEach(([key, value]) => { if (value !== undefined && value !== null) node.setAttribute(key, value); });
    if (text !== undefined) node.textContent = text;
    return node;
  };
  const html = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  };

  // ---------- numbers: seeded noise, generated prices, indicators ----------
  const rng = (seed) => {
    let a = (seed >>> 0) || 1;
    return () => {
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  };
  const gauss = (random) => {
    let u = 0;
    while (!u) u = random();
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * random());
  };
  const along = (path, n, t) => {           // the anchors spread evenly over n points, straight lines between them
    if (n <= 1) return path[0];
    const position = (t * (path.length - 1)) / (n - 1);
    const j = Math.min(path.length - 2, Math.floor(position));
    const part = position - j;
    return path[j] + (path[j + 1] - path[j]) * part;
  };
  const WARMUP = 60;
  // closes that follow the anchors with a little noise that does not drift away from them
  const closes = (path, n, seed, noise, warmup) => {
    const random = rng(seed);
    const size = noise / 100;
    const out = [];
    let wobble = 0;
    for (let t = -warmup; t < n; t += 1) {
      const target = t < 0 ? path[0] : along(path, n, t);
      wobble = 0.55 * wobble + gauss(random) * size * 0.75;
      out.push(Math.max(0.01, target * (1 + wobble)));
    }
    return { values: out, random };
  };
  const generateBars = (spec) => {
    const n = spec.n || 60, seed = spec.seed || 1, noise = spec.noise === undefined ? 1 : spec.noise;
    const { values, random } = closes(spec.path, n, seed, noise, WARMUP);
    const size = noise / 100;
    const bars = values.map((close, index) => {
      const previous = index ? values[index - 1] : close;
      const open = previous * (1 + gauss(random) * size * 0.35);
      const high = Math.max(open, close) * (1 + Math.abs(gauss(random)) * size * 0.45);
      const low = Math.min(open, close) * (1 - Math.abs(gauss(random)) * size * 0.45);
      const move = Math.abs(close / previous - 1);
      const volume = 1000 * (0.65 + 0.5 * random()) * (1 + move * 45);
      return { o: open, h: high, l: low, c: close, v: volume };
    });
    return { bars, shown: n, warmup: WARMUP };
  };
  const explicitBars = (spec) => {
    const random = rng(spec.seed || 7);
    const bars = spec.ohlc.map(([o, h, l, c], index, all) => {
      const previous = index ? all[index - 1][3] : o;
      const volume = 1000 * (0.65 + 0.5 * random()) * (1 + Math.abs(c / previous - 1) * 45);
      return { o, h, l, c, v: volume };
    });
    return { bars, shown: bars.length, warmup: 0 };
  };
  const sma = (xs, n) => xs.map((_, i) => {
    if (i < n - 1) return null;
    let sum = 0;
    for (let k = i - n + 1; k <= i; k += 1) sum += xs[k];
    return sum / n;
  });
  const ema = (xs, n) => {
    const alpha = 2 / (n + 1);
    let value = null;
    return xs.map((x) => {
      if (x === null || x === undefined) return value;
      value = value === null ? x : value + alpha * (x - value);
      return value;
    });
  };
  const wilder = (xs, n) => {                // Wilder's smoothing, seeded by the mean of the first n values
    const out = [];
    let value = null, sum = 0, count = 0;
    xs.forEach((x) => {
      if (value === null) {
        sum += x; count += 1;
        if (count === n) value = sum / n;
        out.push(value);
      } else {
        value = (value * (n - 1) + x) / n;
        out.push(value);
      }
    });
    return out;
  };
  const stdev = (xs, n) => xs.map((_, i) => {
    if (i < n - 1) return null;
    const part = xs.slice(i - n + 1, i + 1);
    const mean = part.reduce((a, b) => a + b, 0) / n;
    return Math.sqrt(part.reduce((a, b) => a + (b - mean) ** 2, 0) / n);
  });
  const indicators = {
    rsi(bars) {
      const c = bars.map((b) => b.c);
      const up = c.map((x, i) => (i ? Math.max(0, x - c[i - 1]) : 0)).slice(1);
      const down = c.map((x, i) => (i ? Math.max(0, c[i - 1] - x) : 0)).slice(1);
      const g = wilder(up, 14), l = wilder(down, 14);
      return { lines: [{ name: 'RSI(14)', data: [null, ...g.map((x, i) => (x === null ? null : l[i] === 0 ? 100 : 100 - 100 / (1 + x / l[i])))] }],
        levels: [70, 30], range: [0, 100] };
    },
    macd(bars) {
      const c = bars.map((b) => b.c);
      const e12 = ema(c, 12), e26 = ema(c, 26);
      const dif = c.map((_, i) => e12[i] - e26[i]);
      const signal = ema(dif, 9);
      return { lines: [{ name: 'DIF', data: dif }, { name: '訊號線(9)', data: signal }],
        hist: dif.map((x, i) => x - signal[i]), levels: [0] };
    },
    kd(bars) {
      let k = 50, d = 50;
      const K = [], D = [];
      bars.forEach((_, i) => {
        if (i < 8) { K.push(null); D.push(null); return; }
        const part = bars.slice(i - 8, i + 1);
        const high = Math.max(...part.map((b) => b.h)), low = Math.min(...part.map((b) => b.l));
        const rsv = high === low ? 50 : ((bars[i].c - low) / (high - low)) * 100;
        k = (2 / 3) * k + rsv / 3; d = (2 / 3) * d + k / 3;
        K.push(k); D.push(d);
      });
      return { lines: [{ name: 'K(9)', data: K }, { name: 'D', data: D }], levels: [80, 20], range: [0, 100] };
    },
    atr(bars) {
      const tr = bars.map((b, i) => (i ? Math.max(b.h - b.l, Math.abs(b.h - bars[i - 1].c), Math.abs(b.l - bars[i - 1].c)) : b.h - b.l));
      return { lines: [{ name: 'ATR(14)', data: wilder(tr, 14) }] };
    },
    obv(bars) {
      let total = 0;
      return { lines: [{ name: 'OBV', data: bars.map((b, i) => {
        if (i) total += b.c > bars[i - 1].c ? b.v : b.c < bars[i - 1].c ? -b.v : 0;
        return total;
      }) }] };
    },
    bias(bars) {
      const c = bars.map((b) => b.c);
      const ma = sma(c, 20);
      return { lines: [{ name: '乖離率(20)%', data: c.map((x, i) => (ma[i] ? ((x - ma[i]) / ma[i]) * 100 : null)) }], levels: [0] };
    },
    adx(bars) {
      const plus = [], minus = [], tr = [];
      bars.forEach((b, i) => {
        if (!i) return;
        const up = b.h - bars[i - 1].h, down = bars[i - 1].l - b.l;
        plus.push(up > down && up > 0 ? up : 0);
        minus.push(down > up && down > 0 ? down : 0);
        tr.push(Math.max(b.h - b.l, Math.abs(b.h - bars[i - 1].c), Math.abs(b.l - bars[i - 1].c)));
      });
      const sp = wilder(plus, 14), sm = wilder(minus, 14), st = wilder(tr, 14);
      const pdi = sp.map((x, i) => (x === null ? null : (100 * x) / st[i]));
      const mdi = sm.map((x, i) => (x === null ? null : (100 * x) / st[i]));
      const dx = pdi.map((x, i) => (x === null ? null : (100 * Math.abs(x - mdi[i])) / ((x + mdi[i]) || 1)));
      const firstDx = dx.findIndex((x) => x !== null);
      const adx = firstDx < 0 ? dx : [...dx.slice(0, firstDx), ...wilder(dx.slice(firstDx), 14)];
      return { lines: [{ name: 'ADX', data: [null, ...adx] }, { name: '+DI', data: [null, ...pdi] }, { name: '−DI', data: [null, ...mdi] }],
        levels: [25], range: [0, null] };
    },
  };
  const overlays = {
    ma5: (c) => [{ name: '5 日均線', data: sma(c, 5) }],
    ma10: (c) => [{ name: '10 日均線', data: sma(c, 10) }],
    ma20: (c) => [{ name: '20 日均線', data: sma(c, 20) }],
    ma60: (c) => [{ name: '60 日均線', data: sma(c, 60) }],
    ema12: (c) => [{ name: 'EMA12', data: ema(c, 12) }],
    ema26: (c) => [{ name: 'EMA26', data: ema(c, 26) }],
    boll: (c) => {
      const mid = sma(c, 20), sd = stdev(c, 20);
      return [{ name: '布林上軌', data: mid.map((m, i) => (m === null ? null : m + 2 * sd[i])), band: 'upper' },
        { name: '布林中線(20)', data: mid }, { name: '布林下軌', data: mid.map((m, i) => (m === null ? null : m - 2 * sd[i])), band: 'lower' }];
    },
    donchian20: (c, bars) => {
      const upper = bars.map((_, i) => (i < 20 ? null : Math.max(...bars.slice(i - 20, i).map((b) => b.h))));
      const lower = bars.map((_, i) => (i < 20 ? null : Math.min(...bars.slice(i - 20, i).map((b) => b.l))));
      return [{ name: '20 日最高', data: upper }, { name: '20 日最低', data: lower }];
    },
  };

  // ---------- axes ----------
  const niceTicks = (low, high, count) => {
    if (low === high) { low -= 1; high += 1; }
    const raw = (high - low) / Math.max(1, count);
    const power = 10 ** Math.floor(Math.log10(raw));
    // the smallest round step that keeps the axis to about ``count`` labels
    const step = [1, 2, 2.5, 5, 10].map((m) => m * power).find((s) => (high - low) / s <= count + 1.5) || raw;
    const ticks = [];
    for (let v = Math.ceil(low / step) * step; v <= high + step * 1e-9; v += step) ticks.push(Math.round(v / step) * step);
    return { ticks, step };
  };
  const extent = (lists, extra = []) => {
    let low = Infinity, high = -Infinity;
    lists.forEach((list) => list.forEach((v) => { if (v !== null && v !== undefined && Number.isFinite(v)) { low = Math.min(low, v); high = Math.max(high, v); } }));
    extra.forEach((v) => { if (Number.isFinite(v)) { low = Math.min(low, v); high = Math.max(high, v); } });
    if (!Number.isFinite(low)) { low = 0; high = 1; }
    return [low, high];
  };
  const pad = ([low, high], share = 0.06) => {
    const span = (high - low) || Math.abs(high) || 1;
    return [low - span * share, high + span * share];
  };
  const linePath = (values, x, y) => {
    let d = '', open = false;
    values.forEach((v, i) => {
      if (v === null || v === undefined || !Number.isFinite(v)) { open = false; return; }
      d += `${open ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`;
      open = true;
    });
    return d;
  };
  const yAxis = (svg, ticks, y, left, right, unit, digits) => {
    if (unit) svg.appendChild(el('text', { x: left - 6, y: 9, class: 'lx-unit', 'text-anchor': 'end' }, `（${unit}）`));
    ticks.forEach((t) => {
      svg.appendChild(el('line', { x1: left, x2: right, y1: y(t), y2: y(t), class: 'lx-grid' }));
      svg.appendChild(el('text', { x: left - 6, y: y(t) + 4, class: 'lx-tick', 'text-anchor': 'end' }, fmt(t, digits)));
    });
  };
  const legend = (items) => {
    const box = html('div', 'lx-legend');
    items.forEach(({ name, cls, dash }) => {
      const item = html('span', 'lx-legend__item');
      const swatch = html('i', `lx-swatch ${cls}${dash ? ' lx-swatch--dash' : ''}`);
      item.append(swatch, document.createTextNode(name));
      box.appendChild(item);
    });
    return box;
  };
  const tipFor = (frame) => {
    let tip = frame.querySelector('.lx-tip');
    if (!tip) { tip = html('div', 'lx-tip'); tip.hidden = true; frame.appendChild(tip); }
    return tip;
  };
  const hover = (frame, svg, count, xOf, left, right, top, bottom, describe) => {
    const cursor = el('line', { class: 'lx-cursor', y1: top, y2: bottom, visibility: 'hidden' });
    svg.appendChild(cursor);
    const tip = tipFor(frame);
    const move = (event) => {
      const box = svg.getBoundingClientRect();
      const scale = svg.viewBox.baseVal.width / box.width;
      const px = (event.clientX - box.left) * scale;
      if (px < left - 4 || px > right + 4) { tip.hidden = true; cursor.setAttribute('visibility', 'hidden'); return; }
      let best = 0, gap = Infinity;
      for (let i = 0; i < count; i += 1) { const g = Math.abs(xOf(i) - px); if (g < gap) { gap = g; best = i; } }
      cursor.setAttribute('x1', xOf(best)); cursor.setAttribute('x2', xOf(best)); cursor.setAttribute('visibility', 'visible');
      tip.innerHTML = describe(best);
      tip.hidden = false;
      const share = xOf(best) / svg.viewBox.baseVal.width;
      tip.style.left = share > 0.55 ? '' : `calc(${share * 100}% + 12px)`;
      tip.style.right = share > 0.55 ? `calc(${(1 - share) * 100}% + 12px)` : '';
    };
    svg.addEventListener('pointermove', move);
    svg.addEventListener('pointerdown', move);
    svg.addEventListener('pointerleave', () => { tip.hidden = true; cursor.setAttribute('visibility', 'hidden'); });
  };
  const escapeHtml = (text) => String(text).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  // ---------- charts ----------
  const seriesValues = (item, fallbackN) => {
    if (item.path) {
      return closes(item.path, item.n || fallbackN || 60, item.seed || 1, item.noise === undefined ? 1 : item.noise, 0).values;
    }
    return item.data;
  };

  const drawLine = (frame, spec, width) => {
    const series = spec.series.map((item, index) => ({ name: item.name, values: seriesValues(item), cls: `lx-s${index}` }));
    const count = Math.max(...series.map((s) => s.values.length));
    const height = Math.round(Math.min(340, Math.max(220, width * 0.5)));
    const left = 50, right = width - 14, top = 18, bottom = height - 28;
    const extra = (spec.hlines || []).map((h) => h.y);
    if (spec.zero) extra.push(0);
    const [low, high] = pad(extent(series.map((s) => s.values), extra));
    const { ticks } = niceTicks(low, high, height > 260 ? 5 : 4);
    const y = (v) => bottom - ((v - low) / (high - low)) * (bottom - top);
    const x = (i) => left + (count > 1 ? (i / (count - 1)) * (right - left) : (right - left) / 2);
    const svg = el('svg', { viewBox: `0 0 ${width} ${height}`, class: 'lx-svg', role: 'img', 'aria-label': spec.title });
    yAxis(svg, ticks, y, left, right, spec.unit);
    if (low < 0 && high > 0) svg.appendChild(el('line', { x1: left, x2: right, y1: y(0), y2: y(0), class: 'lx-zero' }));
    (spec.hlines || []).forEach((h) => {
      svg.appendChild(el('line', { x1: left, x2: right, y1: y(h.y), y2: y(h.y), class: 'lx-hline' }));
      if (h.text) svg.appendChild(el('text', { x: right - 4, y: y(h.y) - 5, class: 'lx-hline__text', 'text-anchor': 'end' }, h.text));
    });
    const labels = spec.x || [];
    if (labels.length) {
      const room = Math.max(2, Math.floor((right - left) / 64));
      const every = Math.max(1, Math.ceil(labels.length / room));
      labels.forEach((label, i) => {
        if (i % every && i !== labels.length - 1) return;
        if (i !== labels.length - 1 && labels.length - 1 - i < every * 0.6) return;
        svg.appendChild(el('text', { x: x(i), y: bottom + 18, class: 'lx-tick', 'text-anchor': i === 0 ? 'start' : i === labels.length - 1 ? 'end' : 'middle' }, label));
      });
    }
    series.forEach((s) => svg.appendChild(el('path', { d: linePath(s.values, x, y), class: `lx-line ${s.cls}` })));
    (spec.marks || []).forEach((mark) => {
      const value = mark.series !== undefined && series[mark.series]
        ? series[mark.series].values[mark.i]
        : series.map((s) => s.values[mark.i]).find((v) => v !== null && v !== undefined);
      if (value === undefined) return;
      svg.appendChild(el('circle', { cx: x(mark.i), cy: y(value), r: 4, class: 'lx-mark' }));
      const above = y(value) - top > 26;
      svg.appendChild(el('text', { x: Math.min(right - 4, Math.max(left + 4, x(mark.i))), y: above ? y(value) - 10 : y(value) + 20,
        class: 'lx-mark__text', 'text-anchor': x(mark.i) < left + 40 ? 'start' : x(mark.i) > right - 40 ? 'end' : 'middle' }, mark.text));
    });
    hover(frame, svg, count, x, left, right, top, bottom, (i) => {
      const head = labels[i] !== undefined ? labels[i] : `第 ${i + 1} 點`;
      return `<b>${escapeHtml(head)}</b>` + series.map((s) => `<span><i class="lx-swatch ${s.cls}"></i>${escapeHtml(s.name)} ${fmt(s.values[i])}${spec.unit ? ` ${escapeHtml(spec.unit)}` : ''}</span>`).join('');
    });
    return { svg, legend: series.length > 1 ? legend(series.map((s) => ({ name: s.name, cls: s.cls }))) : null };
  };

  const drawBar = (frame, spec, width) => {
    const labels = spec.x;
    const series = spec.series.map((item, index) => ({ name: item.name, values: item.data, cls: `lx-s${index}` }));
    const horizontal = spec.horizontal || (width < 520 && labels.length > 5) || labels.some((l) => String(l).length > 8);
    const all = series.flatMap((s) => s.values).filter((v) => v !== null);
    const hlines = spec.hlines || [];                    // reference lines (50%, 1.0 …), drawn across the bars
    const [rawLow, rawHigh] = extent([all], [0, ...hlines.map((h) => h.y)]);
    const [low, high] = [rawLow < 0 ? pad([rawLow, rawHigh], 0.1)[0] : 0, rawHigh > 0 ? pad([rawLow, rawHigh], 0.12)[1] : 0];
    const groups = labels.length, per = series.length;
    const colour = (s, v) => (spec.updown ? (v >= 0 ? 'lx-up' : 'lx-down') : s.cls);
    const digits = Math.max(...all.map((v) => (String(v).split('.')[1] || '').length));
    const valueText = (v) => (v === null ? '' : `${fmt(v, Math.min(2, digits))}${spec.unit && spec.unit.length <= 2 ? spec.unit : ''}`);
    if (horizontal) {
      const longest = Math.max(...labels.map((l) => String(l).length));
      const left = Math.min(width * 0.42, 14 + longest * 13);
      const rowH = per > 1 ? 14 * per + 12 : 26;
      const top = 8, height = top + groups * rowH + 24, right = width - 46, bottom = height - 22;
      const x = (v) => left + ((v - low) / (high - low)) * (right - left);
      const svg = el('svg', { viewBox: `0 0 ${width} ${height}`, class: 'lx-svg', role: 'img', 'aria-label': spec.title });
      niceTicks(low, high, 4).ticks.forEach((t) => {
        svg.appendChild(el('line', { x1: x(t), x2: x(t), y1: top, y2: bottom, class: 'lx-grid' }));
        svg.appendChild(el('text', { x: x(t), y: bottom + 16, class: 'lx-tick', 'text-anchor': 'middle' }, fmt(t)));
      });
      labels.forEach((label, g) => {
        const y0 = top + g * rowH;
        svg.appendChild(el('text', { x: left - 8, y: y0 + rowH / 2 + 4, class: 'lx-label', 'text-anchor': 'end' }, label));
        series.forEach((s, k) => {
          const v = s.values[g];
          if (v === null) return;
          const h = per > 1 ? 12 : 16, yy = y0 + (rowH - h * per - (per - 1) * 2) / 2 + k * (h + 2);
          const a = x(Math.min(0, v)), b = x(Math.max(0, v));
          svg.appendChild(el('rect', { x: a, y: yy, width: Math.max(1, b - a), height: h, rx: 2, class: `lx-bar ${colour(s, v)}` }));
          svg.appendChild(el('text', { x: v >= 0 ? b + 4 : a - 4, y: yy + h - 3, class: 'lx-value', 'text-anchor': v >= 0 ? 'start' : 'end' }, valueText(v)));
        });
      });
      if (low < 0) svg.appendChild(el('line', { x1: x(0), x2: x(0), y1: top, y2: bottom, class: 'lx-zero' }));
      hlines.forEach((h) => {
        svg.appendChild(el('line', { x1: x(h.y), x2: x(h.y), y1: top, y2: bottom, class: 'lx-hline' }));
        if (h.text) svg.appendChild(el('text', { x: x(h.y) + 4, y: top + 10, class: 'lx-hline__text' }, h.text));
      });
      return { svg, legend: per > 1 ? legend(series.map((s) => ({ name: s.name, cls: s.cls }))) : null };
    }
    const height = Math.round(Math.min(320, Math.max(220, width * 0.46)));
    const left = 50, right = width - 10, top = 20, bottom = height - 30;
    const y = (v) => bottom - ((v - low) / (high - low)) * (bottom - top);
    const svg = el('svg', { viewBox: `0 0 ${width} ${height}`, class: 'lx-svg', role: 'img', 'aria-label': spec.title });
    yAxis(svg, niceTicks(low, high, 4).ticks, y, left, right, spec.unit);
    const slot = (right - left) / groups;
    const barW = Math.min(46, (slot * 0.72) / per);
    labels.forEach((label, g) => {
      const center = left + slot * (g + 0.5);
      series.forEach((s, k) => {
        const v = s.values[g];
        if (v === null) return;
        const xx = center - (barW * per) / 2 + k * barW;
        const a = y(Math.max(0, v)), b = y(Math.min(0, v));
        svg.appendChild(el('rect', { x: xx + 1, y: a, width: Math.max(1, barW - 2), height: Math.max(1, b - a), rx: 2, class: `lx-bar ${colour(s, v)}` }));
        if (groups * per <= 14) svg.appendChild(el('text', { x: xx + barW / 2, y: v >= 0 ? a - 5 : b + 13, class: 'lx-value', 'text-anchor': 'middle' }, valueText(v)));
      });
      svg.appendChild(el('text', { x: center, y: bottom + 18, class: 'lx-label', 'text-anchor': 'middle' }, label));
    });
    svg.appendChild(el('line', { x1: left, x2: right, y1: y(0), y2: y(0), class: 'lx-zero' }));
    hlines.forEach((h) => {
      svg.appendChild(el('line', { x1: left, x2: right, y1: y(h.y), y2: y(h.y), class: 'lx-hline' }));
      if (h.text) svg.appendChild(el('text', { x: right - 4, y: y(h.y) - 5, class: 'lx-hline__text', 'text-anchor': 'end' }, h.text));
    });
    return { svg, legend: per > 1 ? legend(series.map((s) => ({ name: s.name, cls: s.cls }))) : null };
  };

  const drawPie = (frame, spec, width) => {
    const total = spec.items.reduce((a, b) => a + b.value, 0) || 1;
    const size = Math.min(240, width * 0.55);
    const svg = el('svg', { viewBox: `0 0 ${size} ${size}`, class: 'lx-svg lx-pie', role: 'img', 'aria-label': spec.title, style: `max-width:${size}px` });
    const r = size / 2 - 6, inner = r * 0.56, cx = size / 2, cy = size / 2;
    let angle = -Math.PI / 2;
    const box = legend([]);
    spec.items.forEach((item, index) => {
      const share = item.value / total, end = angle + share * Math.PI * 2;
      const large = share > 0.5 ? 1 : 0;
      const p = (a, rr) => `${(cx + rr * Math.cos(a)).toFixed(2)},${(cy + rr * Math.sin(a)).toFixed(2)}`;
      const d = share >= 0.9999
        ? `M${p(-Math.PI / 2, r)}A${r},${r} 0 1 1 ${p(Math.PI * 1.5 - 0.0001, r)}L${p(Math.PI * 1.5 - 0.0001, inner)}A${inner},${inner} 0 1 0 ${p(-Math.PI / 2, inner)}Z`
        : `M${p(angle, r)}A${r},${r} 0 ${large} 1 ${p(end, r)}L${p(end, inner)}A${inner},${inner} 0 ${large} 0 ${p(angle, inner)}Z`;
      svg.appendChild(el('path', { d, class: `lx-slice lx-p${index}` }));
      const row = html('span', 'lx-legend__item');
      row.append(html('i', `lx-swatch lx-p${index}`), document.createTextNode(`${item.name} ${fmt(item.value)}${spec.unit || ''}（${fmt(share * 100, 1)}%）`));
      box.appendChild(row);
      angle = end;
    });
    box.classList.add('lx-legend--pie');
    const wrap = html('div', 'lx-pie-wrap');
    wrap.append(svg, box);
    return { svg: wrap, legend: null };
  };

  const drawCandle = (frame, spec, width) => {
    const data = spec.path ? generateBars(spec) : explicitBars(spec);
    const all = data.bars, first = data.warmup, shown = data.shown;
    const bars = all.slice(first);
    const closesAll = all.map((b) => b.c);
    let colour = 0;                              // the band's two edges share one colour; every other line its own
    const over = (spec.overlays || []).flatMap((key) => (overlays[key] ? overlays[key](closesAll, all) : []))
      .map((line) => ({ ...line, data: line.data.slice(first), cls: line.band ? 'lx-oband' : `lx-o${(colour++) % 6}` }));
    const panelKey = spec.panel || 'volume';
    const panel = panelKey === 'none' ? null : panelKey === 'volume'
      ? { volume: true }
      : (() => { const p = indicators[panelKey](all); return { ...p, lines: p.lines.map((l, i) => ({ ...l, data: l.data.slice(first), cls: `lx-o${(i + 3) % 6}` })), hist: p.hist ? p.hist.slice(first) : null }; })();
    const mainH = Math.round(Math.min(300, Math.max(200, width * 0.42)));
    const panelH = panel ? Math.round(mainH * 0.38) : 0;
    const height = mainH + panelH + (panel ? 30 : 22);
    const left = 50, right = width - 12, top = 14, bottom = top + mainH - 10;
    const pTop = bottom + 18, pBottom = pTop + panelH - 6;
    const step = (right - left) / shown;
    const x = (i) => left + step * (i + 0.5);
    const extra = (spec.hlines || []).map((h) => h.y);
    const [low, high] = pad(extent([bars.map((b) => b.h), bars.map((b) => b.l), ...over.map((o) => o.data)], extra), 0.05);
    const y = (v) => bottom - ((v - low) / (high - low)) * (bottom - top);
    const svg = el('svg', { viewBox: `0 0 ${width} ${height}`, class: 'lx-svg lx-candle', role: 'img', 'aria-label': spec.title });
    yAxis(svg, niceTicks(low, high, 4).ticks, y, left, right);
    const band = over.filter((o) => o.band);
    if (band.length === 2) {
      const upper = band.find((o) => o.band === 'upper').data, lower = band.find((o) => o.band === 'lower').data;
      let d = '';
      upper.forEach((v, i) => { if (v !== null) d += `${d ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`; });
      for (let i = lower.length - 1; i >= 0; i -= 1) if (lower[i] !== null) d += `L${x(i).toFixed(1)},${y(lower[i]).toFixed(1)}`;
      svg.appendChild(el('path', { d: `${d}Z`, class: 'lx-band' }));
    }
    (spec.hlines || []).forEach((h) => {
      svg.appendChild(el('line', { x1: left, x2: right, y1: y(h.y), y2: y(h.y), class: 'lx-hline' }));
      if (h.text) svg.appendChild(el('text', { x: right - 4, y: y(h.y) - 5, class: 'lx-hline__text', 'text-anchor': 'end' }, h.text));
    });
    const bodyW = Math.max(1.2, Math.min(12, step * 0.64));
    bars.forEach((b, i) => {
      const up = b.c >= b.o, cls = up ? 'lx-up' : 'lx-down';
      svg.appendChild(el('line', { x1: x(i), x2: x(i), y1: y(b.h), y2: y(b.l), class: `lx-wick ${cls}` }));
      const a = y(Math.max(b.o, b.c)), z = y(Math.min(b.o, b.c));
      svg.appendChild(el('rect', { x: x(i) - bodyW / 2, y: a, width: bodyW, height: Math.max(1, z - a), class: `lx-body ${cls}` }));
    });
    over.forEach((o) => svg.appendChild(el('path', { d: linePath(o.data, x, y), class: `lx-line lx-line--thin ${o.cls}` })));
    const anchorBar = (anchor) => Math.round((anchor * (shown - 1)) / Math.max(1, (spec.path || [0, 0]).length - 1));
    (spec.marks || []).forEach((mark) => {
      const i = mark.i !== undefined ? mark.i : anchorBar(mark.anchor);
      const b = bars[i];
      if (!b) return;
      const neighbours = bars.slice(Math.max(0, i - 4), i + 5);
      const isTop = b.h >= Math.max(...neighbours.map((n) => n.h)) - 1e-9 || (b.c - low) / (high - low) > 0.55;
      const yy = isTop ? y(b.h) - 8 : y(b.l) + 16;
      const clamped = Math.max(top + 10, Math.min(bottom - 2, yy));
      svg.appendChild(el('text', { x: Math.min(right - 6, Math.max(left + 6, x(i))), y: clamped, class: 'lx-mark__text',
        'text-anchor': x(i) < left + 36 ? 'start' : x(i) > right - 36 ? 'end' : 'middle' }, mark.text));
    });
    const spikes = new Map((spec.spikes || []).map((s) => [s.i !== undefined ? s.i : anchorBar(s.anchor), s.x || 2]));
    const volumes = bars.map((b, i) => b.v * (spikes.get(i) || 1));
    let panelLines = [];
    if (panel && panel.volume) {
      const vmax = Math.max(...volumes);
      volumes.forEach((v, i) => {
        const h = (v / vmax) * (pBottom - pTop);
        svg.appendChild(el('rect', { x: x(i) - bodyW / 2, y: pBottom - h, width: bodyW, height: Math.max(0.5, h), class: `lx-body lx-vol ${bars[i].c >= bars[i].o ? 'lx-up' : 'lx-down'}` }));
      });
      svg.appendChild(el('text', { x: left - 6, y: pTop + 10, class: 'lx-tick', 'text-anchor': 'end' }, '量'));
    } else if (panel) {
      const lists = [...panel.lines.map((l) => l.data), ...(panel.hist ? [panel.hist] : [])];
      let [pl, ph] = pad(extent(lists, panel.levels || []), 0.08);
      if (panel.range) { if (panel.range[0] !== null) pl = panel.range[0]; if (panel.range[1] !== null) ph = panel.range[1]; }
      const py = (v) => pBottom - ((v - pl) / (ph - pl)) * (pBottom - pTop);
      svg.appendChild(el('rect', { x: left, y: pTop, width: right - left, height: pBottom - pTop, class: 'lx-panel' }));
      (panel.levels || []).forEach((level) => {
        svg.appendChild(el('line', { x1: left, x2: right, y1: py(level), y2: py(level), class: 'lx-hline' }));
        svg.appendChild(el('text', { x: left - 6, y: py(level) + 4, class: 'lx-tick', 'text-anchor': 'end' }, fmt(level)));
      });
      if (panel.hist) {
        panel.hist.forEach((v, i) => {
          if (v === null) return;
          const a = py(Math.max(0, v)), b = py(Math.min(0, v));
          svg.appendChild(el('rect', { x: x(i) - bodyW / 2, y: a, width: bodyW, height: Math.max(0.5, b - a), class: `lx-body lx-hist ${v >= 0 ? 'lx-up' : 'lx-down'}` }));
        });
      }
      panel.lines.forEach((l) => svg.appendChild(el('path', { d: linePath(l.data, x, py), class: `lx-line lx-line--thin ${l.cls}` })));
      panelLines = panel.lines;
    }
    hover(frame, svg, shown, x, left, right, top, panel ? pBottom : bottom, (i) => {
      const b = bars[i];
      const rows = [`<b>第 ${i + 1} 根${b.c >= b.o ? '（紅 K）' : '（黑 K）'}</b>`,
        `<span>開 ${fmt(b.o)}　高 ${fmt(b.h)}</span>`, `<span>低 ${fmt(b.l)}　收 ${fmt(b.c)}</span>`];
      over.forEach((o) => { if (o.data[i] !== null) rows.push(`<span><i class="lx-swatch ${o.cls}"></i>${escapeHtml(o.name)} ${fmt(o.data[i])}</span>`); });
      panelLines.forEach((l) => { if (l.data[i] !== null) rows.push(`<span><i class="lx-swatch ${l.cls}"></i>${escapeHtml(l.name)} ${fmt(l.data[i])}</span>`); });
      if (panel && panel.volume) rows.push(`<span>成交量 ${fmt(volumes[i], 0)}（示意）</span>`);
      return rows.join('');
    });
    const keys = [{ name: '紅 K：收盤高於開盤', cls: 'lx-up' }, { name: '黑 K：收盤低於開盤', cls: 'lx-down' },
      ...over.filter((o) => !o.band).map((o) => ({ name: o.name, cls: o.cls })),
      ...(band.length ? [{ name: '布林上下軌', cls: band[0].cls }] : []),
      ...panelLines.map((l) => ({ name: l.name, cls: l.cls }))];
    return { svg, legend: legend(keys) };
  };

  const DRAW = { line: drawLine, bar: drawBar, pie: drawPie, candle: drawCandle };
  const charts = [];
  const renderChart = (holder, spec) => {
    const figure = html('figure', 'lx-chart');
    if (spec.title) figure.appendChild(html('figcaption', 'lx-chart__title', spec.title));
    const frame = html('div', 'lx-frame');
    figure.appendChild(frame);
    let legendBox = null;
    const noteBox = spec.note ? html('p', 'lx-chart__note', spec.note) : null;
    const draw = () => {
      const width = Math.max(280, Math.round(frame.clientWidth || holder.clientWidth || 600));
      if (frame.dataset.width === String(width)) return;
      frame.dataset.width = String(width);
      frame.querySelectorAll('svg, .lx-pie-wrap').forEach((node) => node.remove());
      try {
        const drawn = DRAW[spec.type](frame, spec, width);
        frame.insertBefore(drawn.svg, frame.firstChild);
        if (legendBox) legendBox.remove();
        legendBox = drawn.legend;
        if (legendBox) figure.insertBefore(legendBox, frame);
      } catch (error) {
        frame.textContent = `這張圖畫不出來（${error.message}）`;
      }
    };
    if (noteBox) figure.appendChild(noteBox);
    holder.replaceWith(figure);
    charts.push(draw);
    draw();
  };

  const renderFlow = (holder, spec) => {
    const box = html('figure', `lx-flow${spec.loop ? ' lx-flow--loop' : ''}`);
    if (spec.title) box.appendChild(html('figcaption', 'lx-chart__title', spec.title));
    const list = html('ol', 'lx-flow__steps');
    if (spec.steps.length > 4) list.classList.add('lx-flow__steps--many');
    spec.steps.forEach((step, index) => {
      const item = html('li', 'lx-flow__step');
      item.append(html('span', 'lx-flow__no', String(index + 1)), html('span', 'lx-flow__text', step));
      list.appendChild(item);
    });
    box.appendChild(list);
    if (spec.loop) box.appendChild(html('p', 'lx-flow__loop', '↻ 走完一圈又回到第 1 步'));
    holder.replaceWith(box);
  };

  const quizzes = [];
  const renderQuiz = (holder, spec) => {
    const number = quizzes.length + 1;
    const box = html('div', 'lx-quiz');
    box.appendChild(html('p', 'lx-quiz__q', `第 ${number} 題　${spec.q}`));
    const options = html('div', 'lx-quiz__options');
    const why = html('p', 'lx-quiz__why');
    why.hidden = true;
    const state = { answered: false, right: false };
    quizzes.push(state);
    spec.options.forEach((option, index) => {
      const button = html('button', 'lx-quiz__option');
      button.type = 'button';
      button.append(html('b', '', 'ABCD'[index]), document.createTextNode(option));
      button.addEventListener('click', () => {
        if (state.answered) return;
        state.answered = true; state.right = index === spec.answer;
        options.querySelectorAll('button').forEach((other, k) => {
          other.disabled = true;
          if (k === spec.answer) other.classList.add('is-right');
        });
        if (!state.right) button.classList.add('is-wrong');
        why.textContent = `${state.right ? '答對了！' : `正確答案是 ${'ABCD'[spec.answer]}。`}${spec.why}`;
        why.classList.toggle('is-right', state.right);
        why.hidden = false;
        score();
      });
      options.appendChild(button);
    });
    box.append(options, why);
    holder.replaceWith(box);
  };
  const score = () => {
    const box = document.getElementById('learn-score');
    if (!box || !quizzes.length) return;
    const answered = quizzes.filter((q) => q.answered).length, right = quizzes.filter((q) => q.right).length;
    if (answered < quizzes.length) { box.hidden = true; return; }
    box.hidden = false;
    box.textContent = right === quizzes.length ? `小測驗全對（${right}／${quizzes.length}）🎉` : `小測驗答對 ${right}／${quizzes.length} 題；答錯的解釋再看一次就好。`;
  };

  const renderCallouts = (root) => {
    root.querySelectorAll('blockquote').forEach((quote) => {
      const first = quote.querySelector('p');
      if (!first) return;
      const match = first.innerHTML.match(/^\s*\[!([A-Za-z]+)\]\s*/);
      if (!match) return;
      const kind = match[1].toUpperCase();
      const [icon, label] = CALLOUTS[kind] || ['💡', '提醒'];
      let rest = first.innerHTML.slice(match[0].length);
      let title = '';
      const br = rest.search(/<br\s*\/?>/i);
      if (br >= 0) { title = rest.slice(0, br).trim(); rest = rest.slice(br).replace(/^<br\s*\/?>\s*/i, ''); } else { title = rest.trim(); rest = ''; }
      if (title.replace(/<[^>]+>/g, '').trim() === label) title = '';     // 「算一算｜算一算」
      const aside = html('aside', `lx-callout lx-callout--${kind.toLowerCase()}`);
      const head = html('div', 'lx-callout__head');
      head.innerHTML = `<span aria-hidden="true">${icon}</span><b>${label}</b>${title ? `<span class="lx-callout__title">${title}</span>` : ''}`;
      const body = html('div', 'lx-callout__body');
      if (rest.trim()) { const p = document.createElement('p'); p.innerHTML = rest; body.appendChild(p); }
      [...quote.children].slice(1).forEach((child) => body.appendChild(child));
      aside.append(head, body);
      quote.replaceWith(aside);
    });
  };

  const renderLesson = () => {
    const source = document.getElementById('lesson-markdown');
    const body = document.getElementById('lesson-body');
    if (!source || !body) return;
    if (!window.marked) { body.innerHTML = '<p class="muted">課文的排版程式沒有載入（網路連不到 cdn.jsdelivr.net），請重新整理。</p>'; return; }
    const markdown = JSON.parse(source.textContent);
    const blocks = [];
    const text = markdown.replace(/^```(chart|flow|quiz)[ \t]*\r?\n([\s\S]*?)^```[ \t]*$/gm, (whole, kind, json) => {
      blocks.push({ kind, json });
      return `\n<div class="lx-holder" data-block="${blocks.length - 1}"></div>\n`;
    });
    body.innerHTML = window.marked.parse(text, { gfm: true, breaks: true });
    renderCallouts(body);
    body.querySelectorAll('table').forEach((table) => {
      const wrap = html('div', 'lx-table');
      table.replaceWith(wrap);
      wrap.appendChild(table);
    });
    body.querySelectorAll('.lx-holder').forEach((holder) => {
      const block = blocks[Number(holder.dataset.block)];
      let spec;
      try { spec = JSON.parse(block.json); } catch (error) { holder.textContent = `（這個區塊的格式有誤：${error.message}）`; return; }
      if (block.kind === 'chart' && DRAW[spec.type]) renderChart(holder, spec);
      else if (block.kind === 'flow') renderFlow(holder, spec);
      else if (block.kind === 'quiz') renderQuiz(holder, spec);
    });
    let timer = null;
    window.addEventListener('resize', () => { clearTimeout(timer); timer = setTimeout(() => charts.forEach((draw) => draw()), 150); });
    // the lesson tab may be hidden when the page opens on another tab: draw again when it shows
    document.querySelectorAll('.tabset__bar button').forEach((button) => button.addEventListener('click', () => setTimeout(() => charts.forEach((draw) => draw()), 0)));
  };

  // ---------- the timetable's unit picker ----------
  const pickUnit = (number) => {
    document.querySelectorAll('[data-unit]').forEach((unit) => { unit.hidden = unit.dataset.unit !== String(number); });
    document.querySelectorAll('[data-unit-pick]').forEach((chip) => chip.setAttribute('aria-selected', String(chip.dataset.unitPick === String(number))));
    centreChip();
  };
  const centreChip = () => {                    // on a phone the row of units scrolls: keep the chosen one in view
    const row = document.querySelector('.learn-units');
    const chip = row && row.querySelector('[aria-selected="true"]');
    if (chip && row.scrollWidth > row.clientWidth) row.scrollLeft = Math.max(0, chip.offsetLeft - row.offsetLeft - (row.clientWidth - chip.offsetWidth) / 2);
  };
  document.querySelectorAll('.tabset__bar button').forEach((button) => button.addEventListener('click', () => setTimeout(centreChip, 0)));
  document.querySelectorAll('[data-unit-pick]').forEach((chip) => chip.addEventListener('click', () => {
    pickUnit(chip.dataset.unitPick);
    history.replaceState(null, '', `#unit-${chip.dataset.unitPick}`);
  }));
  const fromHash = () => { const m = location.hash.match(/^#unit-(\d+)$/); if (m) pickUnit(m[1]); };
  window.addEventListener('hashchange', fromHash);
  fromHash();

  renderLesson();
})();
