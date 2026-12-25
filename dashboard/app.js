'use strict';
/* Dashboard kho dữ liệu: mọi con số được cuộn (roll-up) từ một khối tháng × quận/huyện × loại giao dịch. */

// ---------- Tiện ích ----------
const $ = id => document.getElementById(id);
function put(node, attrs, kids) {
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
    else if (k === 'style') node.style.cssText = v;
    else node.setAttribute(k, v === true ? '' : v);
  }
  node.append(...kids.flat(Infinity).filter(x => x != null && x !== false));
  return node;
}
const h = (tag, attrs, ...kids) => put(document.createElement(tag), attrs, kids);
const s = (tag, attrs, ...kids) => put(document.createElementNS('http://www.w3.org/2000/svg', tag), attrs, kids);
const nf = (d = 0) => new Intl.NumberFormat('vi-VN', { maximumFractionDigits: d, minimumFractionDigits: d });
const int = v => nf().format(v);
const pct = v => nf(1).format(100 * v) + '%';
function short(v) {
  const a = Math.abs(v);
  if (a >= 1e9) return nf(2).format(v / 1e9) + ' tỷ';
  if (a >= 1e6) return nf(1).format(v / 1e6) + ' triệu';
  return int(v);
}
const czk = v => short(v) + ' CZK';
const sum = a => a.reduce((x, y) => x + y, 0);
const zip = cols => cols[0].map((_, i) => cols.map(c => c[i]));

// ---------- Dữ liệu và bộ lọc ----------
const YEARS = [1993, 1994, 1995, 1996, 1997, 1998];
const { regions: REGIONS, districts: DIST, cats: CATS } = DATA;
const [CM, CD, CC, CN, CA] = DATA.cube;
const REGION_OF = DIST.map(d => d[1]);
const IS_IN = CATS.map(c => c[0] === 'Tiền vào');
const yearOf = m => 1993 + Math.floor(m / 12);
const monthName = m => `T${String(m % 12 + 1).padStart(2, '0')}/${yearOf(m)}`;
const state = { year: null, region: null };
const inYear = (m, y = state.year) => y == null || yearOf(m) === y;
const inRegion = d => state.region == null || REGION_OF[d] === state.region;
const endMonth = (y = state.year) => y == null ? 71 : (y - 1993) * 12 + 11;

/** Cuộn khối theo khóa bất kỳ: Map(khóa -> {n, credit, debit}). */
function roll(key, keep = i => inYear(CM[i]) && inRegion(CD[i])) {
  const out = new Map();
  for (let i = 0; i < CM.length; i++) {
    if (!keep(i)) continue;
    const k = key(i);
    let c = out.get(k);
    if (!c) out.set(k, c = { n: 0, credit: 0, debit: 0 });
    c.n += CN[i];
    if (IS_IN[CC[i]]) c.credit += CA[i]; else c.debit += CA[i];
  }
  for (const c of out.values()) { c.credit /= 10; c.debit /= 10; }
  return out;
}
const ZERO = { n: 0, credit: 0, debit: 0 };
const totalFor = y => roll(() => 0, i => inYear(CM[i], y) && inRegion(CD[i])).get(0) || ZERO;
function balanceAt(m) {
  const r = { accounts: 0, value: 0 };
  const [bm, bd, bn, bv] = DATA.balance;
  for (let i = 0; i < bm.length; i++) if (bm[i] === m && inRegion(bd[i])) { r.accounts += bn[i]; r.value += bv[i]; }
  return r;
}
const customers = zip(DATA.customers).map(([open, d, female, birth, card, loan, balance, segment, order]) => ({ open, d, female, birth, card, loan, balance, segment, order }));
const loans = zip(DATA.loans).map(([m, d, status, principal, duration, negative]) => ({ m, d, status, principal, duration, negative, bad: status === 'B' || status === 'D' }));
const cards = zip(DATA.cards).map(([m, d, type]) => ({ m, d, type }));
const inScope = x => inYear(x.m) && inRegion(x.d);
const scopeText = () => `${state.year ?? '1993–1998'}, ${state.region == null ? 'tất cả vùng' : 'vùng ' + REGIONS[state.region]}`;

// ---------- Tooltip ----------
const tip = $('tip');
function showTip(e, title, rows) {
  tip.replaceChildren(h('div', { class: 't' }, title), ...rows.map(([name, value, color]) =>
    h('div', { class: 'r' }, color && h('i', { style: `background:${color}` }), h('b', {}, value), h('span', {}, name))));
  tip.hidden = false;
  const box = e.clientX ? { x: e.clientX, y: e.clientY } : (r => ({ x: r.left + r.width / 2, y: r.top }))(e.target.getBoundingClientRect());
  const w = tip.offsetWidth, t = tip.offsetHeight;
  tip.style.left = Math.max(6, Math.min(box.x + 14, innerWidth - w - 8)) + 'px';
  tip.style.top = Math.max(6, box.y - t - 12 < 6 ? box.y + 16 : box.y - t - 12) + 'px';
}
const hideTip = () => { tip.hidden = true; };
const hover = (title, rows) => ({ onpointermove: e => showTip(e, title, rows), onpointerleave: hideTip, onfocus: e => showTip(e, title, rows), onblur: hideTip });

// ---------- Biểu đồ ----------
function ticks(min, max, count = 4) {
  if (max <= min) max = min + 1;
  const raw = (max - min) / count, p = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].find(x => x * p >= raw) * p;
  const out = [];
  for (let v = Math.floor(min / step) * step; v < max + step * .999; v += step) out.push(Math.abs(v) < step / 1e6 ? 0 : v);
  return out;
}
const tickText = v => Math.abs(v) >= 1e6 ? nf(Math.abs(v) % 1e6 ? 1 : 0).format(v / 1e6) + ' tr' : Math.abs(v) >= 1e4 ? int(v / 1e3) + 'k' : int(v);
/** Vẽ khi đã biết bề rộng, vẽ lại khi khung đổi kích thước. */
function plot(draw) {
  const el = h('div', { class: 'plot' });
  let last = 0;
  new ResizeObserver(() => {
    const w = Math.floor(el.clientWidth);
    if (w && w !== last) { last = w; el.replaceChildren(draw(w)); }
  }).observe(el);
  return el;
}
const legend = (items, line) => h('div', { class: 'legend' }, items.map(([name, color]) => h('span', {}, h('i', { class: line ? 'ln' : null, style: `background:${color}` }), name)));

function lines({ labels, series, fmt, every, height = 270 }) {
  return plot(w => {
    const L = 52, R = 14, T = 10, B = 26, H = height;
    const t = ticks(0, Math.max(...series.flatMap(x => x.values)));
    const top = t[t.length - 1], x = i => L + (w - L - R) * (labels.length === 1 ? .5 : i / (labels.length - 1)), y = v => T + (H - T - B) * (1 - v / top);
    const svg = s('svg', { width: w, height: H, role: 'img', 'aria-label': series.map(z => z.name).join(', ') + ` từ ${labels[0]} đến ${labels[labels.length - 1]}` });
    for (const v of t) svg.append(s('line', { x1: L, x2: w - R, y1: y(v), y2: y(v), stroke: v ? 'var(--grid)' : 'var(--axis)' }), s('text', { x: L - 8, y: y(v) + 4, 'text-anchor': 'end' }, tickText(v)));
    labels.forEach((l, i) => { if (every(i)) svg.append(s('text', { x: x(i), y: H - 7, 'text-anchor': i ? 'middle' : 'start' }, every(i, true) || l)); });
    for (const z of series) {
      const d = z.values.map((v, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join('');
      if (series.length === 1) svg.append(s('path', { d: `${d}L${x(labels.length - 1)} ${y(0)}L${x(0)} ${y(0)}Z`, fill: z.color, opacity: .1 }));
      svg.append(s('path', { d, fill: 'none', stroke: z.color, 'stroke-width': 2, 'stroke-linejoin': 'round' }));
    }
    const cross = s('g', { visibility: 'hidden' }, s('line', { y1: T, y2: H - B, stroke: 'var(--axis)' }), series.map(z => s('circle', { r: 4.5, fill: z.color, stroke: 'var(--surface)', 'stroke-width': 2 })));
    let at = labels.length - 1;
    const focus = e => {
      const [line, ...dots] = cross.children;
      line.setAttribute('x1', x(at)); line.setAttribute('x2', x(at));
      dots.forEach((c, k) => { c.setAttribute('cx', x(at)); c.setAttribute('cy', y(series[k].values[at])); });
      cross.setAttribute('visibility', 'visible');
      const r = svg.getBoundingClientRect();
      showTip({ clientX: r.left + x(at), clientY: e.clientY || r.top + 60, target: svg }, labels[at], series.map(z => [z.name, fmt(z.values[at]), z.color]));
    };
    const off = () => { cross.setAttribute('visibility', 'hidden'); hideTip(); };
    svg.append(cross, s('rect', {
      x: L, y: T, width: Math.max(0, w - L - R), height: H - T - B, fill: 'transparent', tabindex: 0, 'aria-label': 'Dùng phím trái, phải để xem từng điểm',
      onpointermove: e => { const p = (e.clientX - svg.getBoundingClientRect().left - L) / (w - L - R); at = Math.max(0, Math.min(labels.length - 1, Math.round(p * (labels.length - 1)))); focus(e); },
      onpointerleave: off, onblur: off, onfocus: focus,
      onkeydown: e => { const k = { ArrowLeft: -1, ArrowRight: 1 }[e.key]; if (k) { e.preventDefault(); at = Math.max(0, Math.min(labels.length - 1, at + k)); focus(e); } }
    }));
    return svg;
  });
}

const capped = (x, y, w, H) => { const r = Math.min(4, w / 2, H); return `M${x} ${y + H}V${y + r}q0 ${-r} ${r} ${-r}H${x + w - r}q${r} 0 ${r} ${r}V${y + H}Z`; };
function columns({ labels, series, fmt, valueLabels, height = 250, tipRows }) {
  return plot(w => {
    const L = 48, R = 8, T = 20, tight = labels.some(l => l.length * 6.6 > (w - 56) / labels.length), B = tight ? 42 : 26, H = height;
    const wrap = l => { const k = l.lastIndexOf(' '); return tight && k > 0 ? [l.slice(0, k), l.slice(k + 1)] : [l]; };
    const t = ticks(0, Math.max(...series.flatMap(x => x.values)));
    const top = t[t.length - 1], y = v => T + (H - T - B) * (1 - v / top), band = (w - L - R) / labels.length;
    const bw = Math.min(24, (band * .72 - 2 * (series.length - 1)) / series.length);
    const svg = s('svg', { width: w, height: H, role: 'group', 'aria-label': series.map(z => z.name).join(', ') });
    for (const v of t) svg.append(s('line', { x1: L, x2: w - R, y1: y(v), y2: y(v), stroke: v ? 'var(--grid)' : 'var(--axis)' }), s('text', { x: L - 8, y: y(v) + 4, 'text-anchor': 'end' }, fmt.tick ? fmt.tick(v) : tickText(v)));
    labels.forEach((l, i) => {
      const full = bw * series.length + 2 * (series.length - 1), x0 = L + band * i + (band - full) / 2;
      svg.append(s('g', { class: 'hit', tabindex: 0, role: 'img', 'aria-label': `${l}: ${series.map(z => z.name + ' ' + fmt(z.values[i])).join(', ')}`, ...hover(l, [...series.map(z => [z.name, fmt(z.values[i]), z.color]), ...(tipRows ? tipRows(i) : [])]) },
        s('rect', { x: L + band * i, y: T, width: band, height: H - T - B, fill: 'transparent' }),
        series.map((z, k) => z.values[i] > 0 && s('path', { class: 'mark', d: capped(x0 + k * (bw + 2), y(z.values[i]), bw, y(0) - y(z.values[i])), fill: z.color })),
        valueLabels && s('text', { class: 'strong', x: L + band * (i + .5), y: y(series[0].values[i]) - 6, 'text-anchor': 'middle' }, fmt(series[0].values[i])),
        wrap(l).map((part, k) => s('text', { x: L + band * (i + .5), y: H - B + 19 + k * 15, 'text-anchor': 'middle' }, part))));
    });
    return svg;
  });
}

function bars({ rows, fmt, name, color = 'var(--s1)', labelWidth = 150, click }) {
  return plot(w => {
    const row = 32, L = Math.min(labelWidth, w * .42), R = 86, H = rows.length * row, max = Math.max(...rows.map(r => r.value), 1e-9);
    const svg = s('svg', { width: w, height: H, role: 'group', 'aria-label': name });
    rows.forEach((r, i) => {
      const y = i * row, len = Math.max(r.value > 0 ? 3 : 0, (w - L - R) * r.value / max), c = r.color || color;
      const go = click && (() => click(r));
      svg.append(s('g', { class: 'hit' + (go ? ' click' : ''), tabindex: 0, role: go ? 'button' : 'img', 'aria-label': `${r.label}: ${fmt(r.value)}`, onclick: go, onkeydown: go && (e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } }), ...hover(r.label, [[name, fmt(r.value), c], ...(r.more || [])]) },
        s('rect', { x: 0, y, width: w, height: row, fill: 'transparent' }),
        s('text', { x: 0, y: y + row / 2 + 4 }, r.label),
        len > 0 && s('path', { class: 'mark', opacity: r.faded ? .3 : null, d: `M${L} ${y + 7}H${L + len - Math.min(4, len)}q4 0 4 4V${y + row - 11}q0 4 -4 4H${L}Z`, fill: c }),
        s('text', { class: 'strong', x: L + len + 8, y: y + row / 2 + 4 }, fmt(r.value))));
    });
    return svg;
  });
}

function heat({ rows, cols, value, fmt, name, labelWidth = 92 }) {
  const all = rows.map((_, i) => cols.map((_, j) => value(i, j))), max = Math.max(...all.flat(), 1e-9);
  return h('div', { class: 'heat', style: `grid-template-columns:${labelWidth}px repeat(${cols.length},minmax(0,1fr))` },
    rows.map((r, i) => [h('div', { class: 'rl', title: r }, r), cols.map((c, j) => {
      const v = all[i][j], a = v / max;
      return h('div', { class: 'c', tabindex: 0, style: `background:${shade(a)};color:${inkOn(a)}`, 'aria-label': `${r}, ${c}: ${fmt(v)}`, ...hover(`${c}, ${r}`, [[name, fmt(v), 'var(--s1)']]) }, v ? nf(v < 1e7 ? 1 : 0).format(v / 1e6) : '');
    })]), h('div'), cols.map(c => h('div', { class: 'cl' }, c)));
}
const dark = () => document.documentElement.dataset.theme === 'dark';
const shade = a => `color-mix(in srgb, var(--s1) ${Math.round(4 + 92 * a)}%, var(--surface))`;
const inkOn = a => dark() && a > .8 ? '#0b0b0b' : 'var(--ink)'; // chữ sẫm đạt tương phản trên mọi mức xanh ở nền sáng

// ---------- Thẻ ----------
function tableOf({ head, rows, total }) {
  const num = head.map((_, j) => j > 0 && rows.every(r => /^[-–\d]/.test(r[j]) && !/[a-z]{2}/.test(r[j])));
  const cell = (v, j) => h(j ? 'td' : 'th', { class: num[j] ? 'num' : null, scope: j ? null : 'row' }, v);
  return h('div', { class: 'scroll' }, h('table', {}, h('thead', {}, h('tr', {}, head.map((t, j) => h('th', { scope: 'col', class: num[j] ? 'num' : null }, t)))),
    h('tbody', {}, rows.map(r => h('tr', {}, r.map((v, j) => cell(v, j)))), total && h('tr', { class: 'total' }, total.map((v, j) => cell(v, j))))));
}
/** Mỗi biểu đồ có bản bảng số tương đương, bật bằng nút ở góc. */
function card(width, title, desc, chart, table) {
  const body = h('div', {}, chart);
  const btn = table && h('button', {
    class: 'toggle', type: 'button', 'aria-pressed': 'false', onclick: () => {
      const on = btn.getAttribute('aria-pressed') !== 'true';
      btn.setAttribute('aria-pressed', on); btn.textContent = on ? 'Xem biểu đồ' : 'Xem bảng số';
      body.replaceChildren(...(on ? [tableOf(table())] : [chart].flat()));
    }
  }, 'Xem bảng số');
  body.replaceChildren(...[chart].flat());
  return h('section', { class: 'card ' + width }, h('div', { class: 'card-head' }, h('div', {}, h('h2', {}, title), desc && h('p', { class: 'desc' }, desc)), btn), body);
}
function tile(label, value, unit, now, before, sub, neutral) {
  let note = sub;
  if (state.year != null && state.year > 1993 && before > 0) {
    const g = now / before - 1;
    note = Math.abs(g) < 5e-4 ? `Không đổi so với ${state.year - 1}` : [h('span', { class: 'delta ' + (neutral ? '' : g > 0 ? 'up' : 'down') }, `${g > 0 ? '▲' : '▼'} ${pct(Math.abs(g))}`), ` so với ${state.year - 1}`];
  }
  return h('div', { class: 'tile' }, h('div', { class: 'label' }, label), h('div', { class: 'value' }, value, unit && h('small', {}, ' ' + unit)), h('div', { class: 'sub' }, note));
}
const plain = (label, value, sub) => h('div', { class: 'tile' }, h('div', { class: 'label' }, label), h('div', { class: 'value' }, value), h('div', { class: 'sub' }, sub));
const empty = () => h('p', { class: 'empty' }, 'Không có dữ liệu trong phạm vi đang chọn.');
const pickRegion = r => { state.region = state.region === r.id ? null : r.id; render(); };

function monthSeries() {
  const m = roll(i => CM[i]), from = state.year == null ? 0 : (state.year - 1993) * 12, months = Array.from({ length: state.year == null ? 72 : 12 }, (_, i) => from + i);
  return { months, cells: months.map(k => m.get(k) || ZERO) };
}
const dim = r => ({ ...r, faded: state.region != null && state.region !== r.id });
const byRegion = () => { const m = roll(i => REGION_OF[CD[i]], i => inYear(CM[i])); return [...m].map(([id, c]) => ({ id, label: REGIONS[id], ...c })).sort((a, b) => b.credit - a.credit).map(dim); };

// ---------- Trang ----------
function pageOverview() {
  const now = totalFor(state.year), prev = state.year == null ? ZERO : totalFor(state.year - 1);
  const bal = balanceAt(endMonth()), balPrev = state.year > 1993 ? balanceAt(endMonth(state.year - 1)) : { accounts: 0, value: 0 };
  const { months, cells } = monthSeries(), all = state.year == null;
  const regions = byRegion();
  const ops = [...roll(i => CATS[CC[i]][1])].map(([label, c]) => ({ label, value: c.credit + c.debit, n: c.n })).sort((a, b) => b.value - a.value);
  const best = cells.reduce((b, c, i) => c.credit > cells[b].credit ? i : b, 0);
  const l = loans.filter(inScope), bad = l.filter(x => x.bad).length;
  const facts = [
    [`Tháng có tiền vào cao nhất: ${monthName(months[best])}`, `${czk(cells[best].credit)}, gấp ${nf(1).format(cells[best].credit / (now.credit / months.length))} lần bình quân tháng trong kỳ.`],
    [`Dòng tiền ròng: ${czk(now.credit - now.debit)}`, 'Tiền vào trừ tiền ra. Đây không phải lợi nhuận của ngân hàng.'],
    state.region == null
      ? [`${regions[0].label} dẫn đầu về tiền vào`, `Chiếm ${pct(regions[0].credit / now.credit)} tổng tiền vào của cả 8 vùng.`]
      : [`${REGIONS[state.region]} chiếm ${pct(now.credit / sum([...roll(i => 0, i => inYear(CM[i])).values()].map(c => c.credit)))} tiền vào toàn ngân hàng`, 'So với tổng 8 vùng trong cùng kỳ.'],
    l.length ? [`Tỷ lệ nợ xấu: ${pct(bad / l.length)}`, `${int(bad)} trên ${int(l.length)} khoản vay cấp trong kỳ có trạng thái B hoặc D.`] : ['Không có khoản vay nào được cấp trong kỳ', 'Khoản vay đầu tiên trong dữ liệu là tháng 07/1993.']
  ];
  return [
    h('div', { class: 'tiles' },
      tile('Số giao dịch', int(now.n), null, now.n, prev.n, 'cả 6 năm'), tile('Tiền vào', short(now.credit), 'CZK', now.credit, prev.credit, 'cả 6 năm'),
      tile('Tiền ra', short(now.debit), 'CZK', now.debit, prev.debit, 'cả 6 năm', true), tile('Tổng số dư cuối kỳ', short(bal.value), 'CZK', bal.value, balPrev.value, `tại ${monthName(endMonth())}`),
      tile('Tài khoản đã mở', int(bal.accounts), null, bal.accounts, balPrev.accounts, `tại ${monthName(endMonth())}`)),
    h('div', { class: 'grid' },
      card('w8', 'Dòng tiền theo tháng', 'Đơn vị trục: triệu CZK. Tiền vào thường đạt đỉnh vào tháng 6 và tháng 12, tiền ra vào tháng 1 và tháng 6.', [legend([['Tiền vào', 'var(--s1)'], ['Tiền ra', 'var(--s2)']], true), lines({
        labels: months.map(monthName), fmt: czk, series: [{ name: 'Tiền vào', color: 'var(--s1)', values: cells.map(c => c.credit) }, { name: 'Tiền ra', color: 'var(--s2)', values: cells.map(c => c.debit) }],
        every: (i, text) => all ? i % 12 === 0 && (text ? String(yearOf(i)) : true) : (text ? `T${i + 1}` : true)
      })], () => ({ head: ['Tháng', 'Giao dịch', 'Tiền vào (CZK)', 'Tiền ra (CZK)'], rows: cells.map((c, i) => [monthName(months[i]), int(c.n), int(c.credit), int(c.debit)]), total: ['Tổng', int(now.n), int(now.credit), int(now.debit)] })),
      card('w4', 'Điểm đáng chú ý', scopeText(), h('ul', { class: 'facts' }, facts.map(([a, b]) => h('li', {}, h('b', {}, a), h('span', {}, b))))),
      card('', 'Tiền vào theo vùng chi nhánh', 'Bấm vào một vùng để lọc cả trang, bấm lần nữa để bỏ lọc.', bars({ rows: regions.map(r => ({ ...r, value: r.credit, more: [['Giao dịch', int(r.n)], ['Tiền ra', czk(r.debit)]] })), fmt: short, name: 'Tiền vào', labelWidth: 118, click: pickRegion }),
        () => ({ head: ['Vùng', 'Giao dịch', 'Tiền vào (CZK)', 'Tiền ra (CZK)'], rows: regions.map(r => [r.label, int(r.n), int(r.credit), int(r.debit)]) })),
      card('', 'Giá trị theo hình thức giao dịch', 'Tiền mặt vẫn là hình thức chính trong giai đoạn này.', bars({ rows: ops.map(o => ({ ...o, more: [['Giao dịch', int(o.n)]] })), fmt: short, name: 'Giá trị', labelWidth: 142 }),
        () => ({ head: ['Hình thức', 'Giao dịch', 'Giá trị (CZK)'], rows: ops.map(o => [o.label, int(o.n), int(o.value)]) })))
  ];
}

function pageCash() {
  const now = totalFor(state.year), prev = state.year == null ? ZERO : totalFor(state.year - 1);
  const months = Array.from({ length: 12 }, (_, i) => `T${i + 1}`);
  let rows, key, what;
  if (state.year == null) { rows = YEARS.map(y => [y, String(y)]); key = i => yearOf(CM[i]); what = 'năm'; }
  else if (state.region == null) { rows = REGIONS.map((r, i) => [i, r]); key = i => REGION_OF[CD[i]]; what = 'vùng'; }
  else { rows = DIST.map((d, i) => [i, d[0]]).filter(([i]) => inRegion(i)); key = i => CD[i]; what = 'quận/huyện'; }
  const grid = roll(i => key(i) + '|' + CM[i] % 12), at = (i, j) => (grid.get(rows[i][0] + '|' + j) || ZERO).credit;
  const purpose = dir => [...roll(i => CATS[CC[i]][2], i => inYear(CM[i]) && inRegion(CD[i]) && CATS[CC[i]][0] === dir)].map(([label, c]) => ({ label, value: c.credit + c.debit, more: [['Giao dịch', int(c.n)]], n: c.n })).sort((a, b) => b.value - a.value);
  const credit = purpose('Tiền vào'), debit = purpose('Tiền ra');
  const dist = [...roll(i => CD[i])].map(([d, c]) => ({ d, ...c })).sort((a, b) => b.credit - a.credit);
  const purposeTable = r => () => ({ head: ['Mục đích', 'Giao dịch', 'Giá trị (CZK)'], rows: r.map(x => [x.label, int(x.n), int(x.value)]) });
  return [
    h('div', { class: 'tiles' }, tile('Tiền vào', short(now.credit), 'CZK', now.credit, prev.credit, 'cả 6 năm'), tile('Tiền ra', short(now.debit), 'CZK', now.debit, prev.debit, 'cả 6 năm', true),
      tile('Dòng tiền ròng', short(now.credit - now.debit), 'CZK', now.credit - now.debit, prev.credit - prev.debit, 'tiền vào trừ tiền ra'),
      tile('Giá trị bình quân một giao dịch', int((now.credit + now.debit) / now.n), 'CZK', (now.credit + now.debit) / now.n, prev.n ? (prev.credit + prev.debit) / prev.n : 0, 'cả 6 năm')),
    h('div', { class: 'grid' },
      card('w12', `Tiền vào theo tháng và ${what}`, 'Triệu CZK. Ô càng đậm, tiền vào càng lớn. Chọn năm rồi chọn vùng để khoan xuống chi tiết hơn.', heat({ rows: rows.map(r => r[1]), cols: months, value: at, fmt: czk, name: 'Tiền vào', labelWidth: 122 }),
        () => ({ head: [what[0].toUpperCase() + what.slice(1), ...months], rows: rows.map((r, i) => [r[1], ...months.map((_, j) => int(at(i, j)))]) })),
      card('', 'Tiền vào theo mục đích', '"Không ghi rõ" là giao dịch nguồn không có mã mục đích.', bars({ rows: credit, fmt: short, name: 'Tiền vào', labelWidth: 142 }), purposeTable(credit)),
      card('', 'Tiền ra theo mục đích', 'Chi phí hộ gia đình là khoản chi có mã lớn nhất.', bars({ rows: debit, fmt: short, name: 'Tiền ra', color: 'var(--s2)', labelWidth: 142 }), purposeTable(debit)),
      card('w12', 'Xếp hạng quận/huyện theo tiền vào', `${dist.length} quận/huyện có chi nhánh trong phạm vi đang chọn.`, tableOf({ head: ['Quận/huyện', 'Vùng', 'Giao dịch', 'Tiền vào (CZK)', 'Tiền ra (CZK)', 'Ròng (CZK)'], rows: dist.map(r => [DIST[r.d][0], REGIONS[REGION_OF[r.d]], int(r.n), int(r.credit), int(r.debit), int(r.credit - r.debit)]) })))
  ];
}

const GROUPS = [['Dưới 18', 0, 17], ['18–29', 18, 29], ['30–44', 30, 44], ['45–59', 45, 59], ['Từ 60', 60, 200]];
function pageCustomers() {
  const end = endMonth(), y = yearOf(end), list = customers.filter(c => c.open <= end && inRegion(c.d)), n = list.length;
  const has = { card: c => c.card != null && c.card <= end, loan: c => c.loan != null && c.loan <= end, order: c => c.order };
  const share = (a, f) => a.length ? a.filter(f).length / a.length : 0;
  const ages = GROUPS.map(([label, lo, hi]) => { const g = list.filter(c => y - c.birth >= lo && y - c.birth <= hi); return { label, all: g, men: g.filter(c => !c.female).length, women: g.filter(c => c.female).length }; });
  const segs = ['Cao', 'Khá', 'Trung bình', 'Thấp'].map(label => { const g = list.filter(c => c.segment === label); return { label, g, card: share(g, has.card), loan: share(g, has.loan), order: share(g, has.order), balance: g.length ? sum(g.map(c => c.balance)) / g.length : 0 }; });
  const opened = YEARS.filter(v => v <= y).map(v => list.filter(c => yearOf(c.open) === v).length);
  const target = REGIONS.map((label, id) => ({ id, label, value: customers.filter(c => c.open <= end && REGION_OF[c.d] === id && c.segment === 'Cao' && !has.card(c)).length })).filter(r => r.value).sort((a, b) => b.value - a.value).map(dim);
  return [
    h('div', { class: 'tiles' }, plain('Chủ tài khoản', int(n), `tại ${monthName(end)}`), plain('Nữ', pct(share(list, c => c.female)), `${int(list.filter(c => c.female).length)} người`), plain('Tuổi bình quân', nf(1).format(sum(list.map(c => y - c.birth)) / n), `tính đến cuối năm ${y}`),
      plain('Có thẻ', pct(share(list, has.card)), `${int(list.filter(has.card).length)} tài khoản`), plain('Có khoản vay', pct(share(list, has.loan)), `${int(list.filter(has.loan).length)} tài khoản`)),
    h('div', { class: 'grid' },
      card('', 'Chủ tài khoản theo tuổi và giới tính', `Mỗi tài khoản có đúng một chủ sở hữu. Tuổi tính tại cuối năm ${y}.`, [legend([['Nam', 'var(--s1)'], ['Nữ', 'var(--s2)']]), columns({ labels: ages.map(a => a.label), fmt: int, series: [{ name: 'Nam', color: 'var(--s1)', values: ages.map(a => a.men) }, { name: 'Nữ', color: 'var(--s2)', values: ages.map(a => a.women) }] })],
        () => ({ head: ['Nhóm tuổi', 'Nam', 'Nữ', 'Tổng'], rows: ages.map(a => [a.label, int(a.men), int(a.women), int(a.all.length)]) })),
      card('', 'Tài khoản mở mới theo năm', 'Không có tài khoản nào mở trong năm 1998, vì vậy số tài khoản giữ nguyên 4.500.', columns({ labels: YEARS.filter(v => v <= y).map(String), fmt: int, valueLabels: true, series: [{ name: 'Tài khoản mở mới', color: 'var(--s1)', values: opened }] }),
        () => ({ head: ['Năm', 'Tài khoản mở mới'], rows: opened.map((v, i) => [String(1993 + i), int(v)]) })),
      card('w7', 'Sở hữu sản phẩm theo phân khúc số dư', 'Bốn phân khúc bằng nhau theo số dư bình quân toàn kỳ. Số dư càng cao, tỷ lệ có thẻ và vay càng lớn.', [legend([['Có thẻ', 'var(--s1)'], ['Có khoản vay', 'var(--s2)'], ['Có lệnh định kỳ', 'var(--s3)']]), columns({ labels: segs.map(x => x.label), fmt: Object.assign(v => pct(v), { tick: v => int(v * 100) + '%' }), series: [['Có thẻ', 'card', 1], ['Có khoản vay', 'loan', 2], ['Có lệnh định kỳ', 'order', 3]].map(([name, k, c]) => ({ name, color: `var(--s${c})`, values: segs.map(x => x[k]) })), tipRows: i => [['Tài khoản', int(segs[i].g.length)], ['Số dư bình quân', czk(segs[i].balance)]] })],
        () => ({ head: ['Phân khúc', 'Tài khoản', 'Số dư bình quân (CZK)', 'Có thẻ', 'Có khoản vay', 'Có lệnh định kỳ'], rows: segs.map(x => [x.label, int(x.g.length), int(x.balance), pct(x.card), pct(x.loan), pct(x.order)]) })),
      card('w5', 'Tiềm năng phát hành thẻ', 'Tài khoản thuộc phân khúc Cao nhưng chưa có thẻ.', target.length ? bars({ rows: target, fmt: int, name: 'Tài khoản', labelWidth: 118, click: pickRegion }) : empty(), () => ({ head: ['Vùng', 'Tài khoản'], rows: target.map(r => [r.label, int(r.value)]) })))
  ];
}

function pageCredit() {
  const l = loans.filter(inScope), k = cards.filter(inScope), n = l.length;
  if (!n) return [h('section', { class: 'card' }, empty())];
  const rate = a => a.length ? a.filter(x => x.bad).length / a.length : 0;
  const group = (label, f) => { const g = l.filter(f); return { label, g, value: rate(g), more: [['Khoản vay', int(g.length)], ['Có nợ', int(g.filter(x => x.bad).length)]] }; };
  const table = (name, r) => () => ({ head: [name, 'Khoản vay', 'Có nợ', 'Tỷ lệ nợ xấu'], rows: r.map(x => [x.label, int(x.g.length), int(x.g.filter(z => z.bad).length), pct(x.value)]) });
  const status = ['A', 'C', 'B', 'D'].map(c => { const g = l.filter(x => x.status === c); return { label: `${c}: ${DATA.loanStatus[c]}`, value: g.length, color: 'BD'.includes(c) ? 'var(--s2)' : 'var(--s1)', money: sum(g.map(x => x.principal)), more: [['Tiền gốc', czk(sum(g.map(x => x.principal)))]] }; });
  const region = REGIONS.map((label, id) => { const g = loans.filter(x => inYear(x.m) && REGION_OF[x.d] === id); return { id, label, g, value: rate(g), more: [['Khoản vay', int(g.length)], ['Có nợ', int(g.filter(x => x.bad).length)]] }; }).filter(r => r.g.length).sort((a, b) => b.value - a.value).map(dim);
  const size = [['Dưới 100 nghìn', 0, 1e5], ['100–200 nghìn', 1e5, 2e5], ['200–300 nghìn', 2e5, 3e5], ['Từ 300 nghìn', 3e5, 1e9]].map(([label, a, b]) => group(label, x => x.principal >= a && x.principal < b)).filter(r => r.g.length);
  const signal = [group('Từng âm trước khi vay', x => x.negative), group('Không âm trước khi vay', x => !x.negative)].filter(r => r.g.length);
  const years = YEARS.filter(y => k.some(c => yearOf(c.m) === y)), types = [['classic', 'Classic'], ['junior', 'Junior'], ['gold', 'Gold']];
  const count = (t, y) => k.filter(c => c.type === t && yearOf(c.m) === y).length;
  const RATE = Object.assign(v => pct(v), { tick: v => nf(0).format(v * 100) + '%' });
  return [
    h('div', { class: 'tiles' }, plain('Khoản vay được cấp', int(n), scopeText()), plain('Tổng tiền gốc', short(sum(l.map(x => x.principal))), 'CZK'), plain('Khoản vay bình quân', int(sum(l.map(x => x.principal)) / n), 'CZK'), plain('Tỷ lệ nợ xấu', pct(rate(l)), `${int(l.filter(x => x.bad).length)} khoản vay trạng thái B, D`), plain('Thẻ phát hành', int(k.length), scopeText())),
    h('div', { class: 'grid' },
      card('', 'Khoản vay theo trạng thái', 'Trạng thái ghi nhận tại thời điểm trích dữ liệu, không phải theo từng năm.', [legend([['Trả tốt', 'var(--s1)'], ['Có nợ', 'var(--s2)']]), bars({ rows: status, fmt: int, name: 'Khoản vay', labelWidth: 178 })], () => ({ head: ['Trạng thái', 'Khoản vay', 'Tiền gốc (CZK)'], rows: status.map(x => [x.label, int(x.value), int(x.money)]) })),
      card('', 'Tín hiệu cảnh báo sớm', 'Tỷ lệ nợ xấu theo việc tài khoản từng có số dư âm trước ngày vay. Nhóm này nhỏ, nên coi là gợi ý để kiểm tra thêm.', bars({ rows: signal, fmt: pct, name: 'Tỷ lệ nợ xấu', color: 'var(--s2)', labelWidth: 178 }), table('Nhóm', signal)),
      card('', 'Tỷ lệ nợ xấu theo vùng', 'Bấm vào một vùng để lọc. Rê chuột để xem số khoản vay của từng nhóm.', bars({ rows: region, fmt: pct, name: 'Tỷ lệ nợ xấu', color: 'var(--s2)', labelWidth: 118, click: pickRegion }), table('Vùng', region)),
      card('', 'Tỷ lệ nợ xấu theo quy mô khoản vay', 'Tiền gốc, CZK.', columns({ labels: size.map(x => x.label), fmt: RATE, valueLabels: true, series: [{ name: 'Tỷ lệ nợ xấu', color: 'var(--s2)', values: size.map(x => x.value) }], tipRows: i => size[i].more }), table('Quy mô', size)),
      card('w12', 'Thẻ phát hành theo năm và hạng thẻ', 'Phần lớn thẻ được phát hành trong hai năm cuối.', k.length ? [legend(types.map(([, name], i) => [name, `var(--s${i + 1})`])), columns({ labels: years.map(String), fmt: int, series: types.map(([t, name], i) => ({ name, color: `var(--s${i + 1})`, values: years.map(y => count(t, y)) })) })] : empty(), k.length ? () => ({ head: ['Năm', ...types.map(t => t[1]), 'Tổng'], rows: years.map(y => [String(y), ...types.map(([t]) => int(count(t, y))), int(k.filter(c => yearOf(c.m) === y).length)]) }) : null))
  ];
}

// ---------- Học máy ----------
const ml = { share: 20 };
const scored = zip(DATA.ml.scores).map(([id, score, band, bad, principal, year, region]) => ({ id, score, band, bad, principal, year, region }));
function pageML() {
  const M = DATA.ml, info = M.info.risk, n = scored.length, allBad = sum(scored.map(x => x.bad)), base = allBad / n;
  const caught = share => { const top = scored.slice(0, Math.round(n * share / 100)); return { n: top.length, bad: sum(top.map(x => x.bad)) }; };
  const names = [...new Set(M.metrics.map(x => x.model_name))], cv = names.map(k => M.metrics.find(x => x.model_name === k && x.roc_auc_std != null)), later = names.map(k => M.metrics.find(x => x.model_name === k && x.roc_auc_std == null));
  const best = cv.find(x => x.is_selected), shortName = k => k.replace('Quy tắc: từng âm số dư', 'Quy tắc âm số dư');
  const bands = ['Cao', 'Trung bình', 'Thấp'].map(label => { const g = scored.filter(x => x.band === label), bad = sum(g.map(x => x.bad)); return { label, n: g.length, bad, value: bad / g.length }; });
  const steps = Array.from({ length: 21 }, (_, i) => i * 5), pick = caught(ml.share), top = M.importance.slice(0, 8), seg = M.segments;
  const RATE = Object.assign(v => pct(v), { tick: v => int(v * 100) + '%' }), AUC = Object.assign(v => nf(2).format(v), { tick: v => nf(1).format(v) }), P = v => nf(0).format(v) + '%';
  const most = k => seg.reduce((a, b) => b[k] > a[k] ? b : a);
  const chosen = M.clusters.find(x => x.is_selected);
  return [
    h('div', { class: 'tiles' }, plain('ROC-AUC', nf(2).format(best.roc_auc), `${best.model_name}, ngẫu nhiên là 0,50`), plain('PR-AUC', nf(2).format(best.pr_auc), `ngẫu nhiên là ${nf(2).format(base)}`),
      plain('Nợ xấu nằm trong 20% điểm cao nhất', pct(caught(20).bad / allBad), `${caught(20).bad} trên ${allBad} khoản nợ xấu`), plain('Cụm khách hàng', String(seg.length), `${int(sum(seg.map(x => x.n)))} tài khoản, K-means`)),
    h('div', { class: 'grid' },
      card('w7', 'Rà soát theo điểm rủi ro bắt được bao nhiêu nợ xấu', 'Trục ngang: phần khoản vay được rà soát, từ điểm cao xuống thấp. Trục dọc: phần trăm nợ xấu bắt được.', [legend([['Theo mô hình', 'var(--s1)'], ['Chọn ngẫu nhiên', 'var(--ink2)']], true), lines({
        labels: steps.map(x => `Rà soát ${x}% khoản vay`), fmt: P, every: (i, text) => i % 4 === 0 && (text ? `${i * 5}%` : true),
        series: [{ name: 'Theo mô hình', color: 'var(--s1)', values: steps.map(x => 100 * caught(x).bad / allBad) }, { name: 'Chọn ngẫu nhiên', color: 'var(--ink2)', values: steps }]
      })], () => ({ head: ['Rà soát', 'Khoản vay', 'Nợ xấu bắt được', 'Tỷ lệ bắt được'], rows: steps.slice(1).map(x => { const c = caught(x); return [x + '%', int(c.n), int(c.bad), pct(c.bad / allBad)]; }) })),
      card('w5', 'Nếu chỉ đủ người rà soát một phần hồ sơ', 'Chọn tỷ lệ hồ sơ ngân hàng có thể xem kỹ.', [
        h('div', { class: 'tabs', role: 'group', 'aria-label': 'Tỷ lệ hồ sơ rà soát' }, [10, 20, 30, 50].map(x => h('button', { type: 'button', 'aria-pressed': String(x === ml.share), onclick: () => { ml.share = x; keepScroll(); } }, x + '%'))),
        h('ul', { class: 'facts' }, [
          [`Bắt được ${pick.bad} trên ${allBad} khoản nợ xấu`, `Rà soát ${int(pick.n)} khoản vay có điểm cao nhất, bắt được ${pct(pick.bad / allBad)} nợ xấu.`],
          [`${pct(pick.bad / pick.n)} hồ sơ được rà soát là nợ xấu`, `Tỷ lệ chung là ${pct(base)}, tức cao gấp ${nf(1).format(pick.bad / pick.n / base)} lần.`],
          [`Chọn ngẫu nhiên chỉ bắt được khoảng ${int(pick.n * base)} khoản`, 'Với cùng số hồ sơ phải xem.'],
          ['Điểm dùng để xếp hạng, không phải xác suất', 'Mỗi khoản vay được chấm bởi các mô hình chưa từng học trên chính nó.']].map(([a, b]) => h('li', {}, h('b', {}, a), h('span', {}, b))))]),
      card('w7', 'So sánh mô hình bằng PR-AUC', `Càng cao càng tốt. Kiểm định chéo: ${info.folds} phần, lặp ${info.repeats} lần. Theo thời gian: học trước 1997, kiểm tra trên 1997–1998.`, [legend([['Kiểm định chéo', 'var(--s1)'], ['Theo thời gian', 'var(--s3)']]), columns({
        labels: names.map(shortName), fmt: AUC, series: [{ name: 'Kiểm định chéo', color: 'var(--s1)', values: cv.map(x => x.pr_auc) }, { name: 'Theo thời gian', color: 'var(--s3)', values: later.map(x => x.pr_auc) }],
        tipRows: i => [['ROC-AUC kiểm định chéo', nf(2).format(cv[i].roc_auc)], ['ROC-AUC theo thời gian', nf(2).format(later[i].roc_auc)], ...(cv[i].is_selected ? [['mô hình được chọn', '✓']] : [])]
      })], () => ({ head: ['Mô hình', 'PR-AUC kiểm định chéo', 'ROC-AUC kiểm định chéo', 'PR-AUC theo thời gian', 'ROC-AUC theo thời gian'], rows: names.map((k, i) => [k + (cv[i].is_selected ? ' (được chọn)' : ''), `${nf(2).format(cv[i].pr_auc)} ± ${nf(2).format(cv[i].pr_auc_std)}`, `${nf(2).format(cv[i].roc_auc)} ± ${nf(2).format(cv[i].roc_auc_std)}`, nf(2).format(later[i].pr_auc), nf(2).format(later[i].roc_auc)]) })),
      card('w5', 'Đặc trưng quan trọng nhất', 'Mức giảm PR-AUC khi xáo trộn từng đặc trưng. Lịch sử số dư quan trọng hơn quy mô khoản vay.', bars({ rows: top.map(([label, value, sd]) => ({ label, value: Math.max(0, value), more: [['Độ lệch chuẩn', nf(3).format(sd)]] })), fmt: v => nf(3).format(v), name: 'Mức giảm PR-AUC', labelWidth: 158 }),
        () => ({ head: ['Đặc trưng', 'Mức giảm PR-AUC', 'Độ lệch chuẩn'], rows: M.importance.map(([a, b, c]) => [a, nf(3).format(b), nf(3).format(c)]) })),
      card('w5', 'Tỷ lệ nợ xấu thực tế theo nhóm điểm', 'Cao: 20% điểm cao nhất. Trung bình: 30% tiếp theo. Thấp: còn lại.', columns({ height: 400, labels: bands.map(x => x.label), fmt: RATE, valueLabels: true, series: [{ name: 'Tỷ lệ nợ xấu', color: 'var(--s2)', values: bands.map(x => x.value) }], tipRows: i => [['Khoản vay', int(bands[i].n)], ['Nợ xấu', int(bands[i].bad)]] }),
        () => ({ head: ['Nhóm điểm', 'Khoản vay', 'Nợ xấu', 'Tỷ lệ nợ xấu'], rows: bands.map(x => [x.label, int(x.n), int(x.bad), pct(x.value)]) })),
      card('w7', 'Khoản vay có điểm rủi ro cao nhất', '50 khoản đầu bảng, đối chiếu với kết quả trả nợ thực tế. Cuộn xuống để thấy các trường hợp mô hình đoán sai.', tableOf({ head: ['Hạng', 'Mã vay', 'Năm', 'Vùng', 'Tiền gốc (CZK)', 'Điểm (0–100)', 'Thực tế'], rows: scored.slice(0, 50).map((x, i) => [String(i + 1), String(x.id), String(x.year), x.region, int(x.principal), int(100 * x.score), h('span', { class: 'badge ' + (x.bad ? 'FAIL' : 'PASS') }, x.bad ? '✕ Nợ xấu' : '✓ Trả tốt')]) })),
      card('w5', 'Bốn cụm khách hàng', `Phân cụm theo tiền vào, số dư, tần suất giao dịch và tỷ trọng tiền mặt. Silhouette ${nf(2).format(chosen.silhouette)}: các cụm chuyển tiếp dần, không tách hẳn.`, [bars({ rows: seg.map(x => ({ label: x.name, value: x.n, more: [['Tiền vào mỗi tháng', czk(x.credit)], ['Tuổi bình quân', nf(0).format(x.age)]] })), fmt: int, name: 'Tài khoản', labelWidth: 138 }), h('ul', { class: 'facts', style: 'margin-top:16px' }, [[`${most('card').name} dùng thẻ nhiều nhất`, `${pct(most('card').card)} tài khoản đã có thẻ.`], [`${most('negative').name} dễ âm số dư nhất`, `${pct(most('negative').negative)} tài khoản từng có số dư âm.`]].map(([a, b]) => h('li', {}, h('b', {}, a), h('span', {}, b))))],
        () => ({ head: ['Số cụm thử', 'Silhouette', 'Độ ổn định'], rows: M.clusters.map(x => [x.cluster_count + (x.is_selected ? ' (được chọn)' : ''), nf(2).format(x.silhouette), nf(2).format(x.stability)]) })),
      card('w7', 'Sản phẩm đang dùng theo cụm', 'Thẻ, khoản vay và lệnh định kỳ không tham gia phân cụm, nhưng khác nhau rõ giữa các cụm.', [legend([['Có thẻ', 'var(--s1)'], ['Có khoản vay', 'var(--s2)'], ['Có lệnh định kỳ', 'var(--s3)']]), columns({ labels: seg.map(x => x.name), fmt: RATE, series: [['Có thẻ', 'card', 1], ['Có khoản vay', 'loan', 2], ['Có lệnh định kỳ', 'standing', 3]].map(([name, k, c]) => ({ name, color: `var(--s${c})`, values: seg.map(x => x[k]) })) })],
        () => ({ head: ['Cụm', 'Có thẻ', 'Có khoản vay', 'Có lệnh định kỳ'], rows: seg.map(x => [x.name, pct(x.card), pct(x.loan), pct(x.standing)]) })),
      card('w12', 'Hồ sơ từng cụm', 'Giá trị bình quân của mỗi cụm. Tuổi tính tại cuối năm 1998.', tableOf({ head: ['Cụm', 'Tài khoản', 'Tiền vào/tháng (CZK)', 'Số dư bình quân (CZK)', 'Giao dịch/tháng', 'Tỷ trọng tiền mặt', 'Tuổi', 'Từng âm số dư'], rows: seg.map(x => [x.name, int(x.n), int(x.credit), int(x.balance), nf(1).format(x.tx), pct(x.cash), nf(1).format(x.age), pct(x.negative)]) })))
  ];
}

// ---------- Khám phá OLAP ----------
const qOf = m => Math.floor(m / 3);
const LEVELS = {
  year: { axis: 'time', name: 'Năm', key: i => yearOf(CM[i]), label: k => String(k), sql: 'd.year', down: 'quarter' },
  quarter: { axis: 'time', name: 'Quý', key: i => qOf(CM[i]), label: k => `Q${k % 4 + 1}/${1993 + Math.floor(k / 4)}`, sql: "'Q'||d.quarter||'/'||d.year", order: 'd.year, d.quarter', down: 'month', up: 'year' },
  month: { axis: 'time', name: 'Tháng', key: i => CM[i], label: monthName, sql: 'd.year_month', up: 'quarter' },
  region: { axis: 'geo', name: 'Vùng', key: i => REGION_OF[CD[i]], label: k => REGIONS[k], sql: 'g.region_name', down: 'district' },
  district: { axis: 'geo', name: 'Quận/huyện', key: i => CD[i], label: k => DIST[k][0], sql: 'g.district_name', up: 'region' },
  direction: { axis: 'type', name: 'Chiều tiền', key: i => CATS[CC[i]][0], label: k => k, sql: 'c.direction', down: 'operation' },
  operation: { axis: 'type', name: 'Hình thức', key: i => CATS[CC[i]][1], label: k => k, sql: 'c.operation_name', down: 'purpose', up: 'direction' },
  purpose: { axis: 'type', name: 'Mục đích', key: i => CATS[CC[i]][2], label: k => k, sql: 'c.purpose_name', up: 'operation' }
};
const AXES = { time: 'Thời gian', geo: 'Địa bàn', type: 'Loại giao dịch' };
const MEASURES = {
  credit: { name: 'Tiền vào (triệu CZK)', get: c => c.credit / 1e6, d: 1, sql: 'ROUND(SUM(f.credit_cents)/1e8, 1)' },
  debit: { name: 'Tiền ra (triệu CZK)', get: c => c.debit / 1e6, d: 1, sql: 'ROUND(SUM(f.debit_cents)/1e8, 1)' },
  net: { name: 'Dòng tiền ròng (triệu CZK)', get: c => (c.credit - c.debit) / 1e6, d: 1, sql: 'ROUND(SUM(f.credit_cents - f.debit_cents)/1e8, 1)' },
  n: { name: 'Số giao dịch', get: c => c.n, d: 0, sql: 'COUNT(*)' },
  avg: { name: 'Giá trị bình quân (CZK)', get: c => c.n ? (c.credit + c.debit) / c.n : 0, d: 0, sql: 'ROUND(AVG(f.amount_cents)/100.0)' }
};
const olap = { rows: 'region', cols: 'year', measure: 'credit', slices: {}, op: ['Bắt đầu', 'chọn chiều cho dòng và cột, hoặc bấm vào tên một dòng để khoan xuống.'] };
/** Các lát cắt đang có, gồm cả bộ lọc năm và vùng dùng chung. */
const cuts = () => ({ ...olap.slices, ...(state.year != null && { year: state.year }), ...(state.region != null && { region: state.region }) });
function setCut(level, key) {
  if (level === 'year') state.year = key; else if (level === 'region') state.region = key;
  else if (key == null) delete olap.slices[level]; else olap.slices[level] = key;
}
function olapSql() {
  const c = cuts(), r = LEVELS[olap.rows], k = LEVELS[olap.cols], used = new Set([r.axis, k.axis, ...Object.keys(c).map(x => LEVELS[x].axis)]);
  const lit = v => typeof v === 'number' ? v : `'${v}'`;
  const where = Object.entries(c).map(([l, v]) => l === 'quarter' ? `d.year = ${1993 + Math.floor(v / 4)} AND d.quarter = ${v % 4 + 1}` : `${LEVELS[l].sql} = ${lit(l === 'year' ? v : LEVELS[l].label(v))}`);
  return [`SELECT ${r.sql} AS dong,`, `       ${k.sql} AS cot,`, `       ${MEASURES[olap.measure].sql} AS gia_tri`, 'FROM fact_transaction f',
    used.has('time') && 'JOIN dim_date d ON d.date_key = f.date_key', used.has('geo') && 'JOIN dim_district g ON g.district_key = f.branch_district_key', used.has('type') && 'JOIN dim_transaction_category c ON c.category_key = f.category_key',
    where.length && 'WHERE ' + where.join('\n  AND '), 'GROUP BY 1, 2', `ORDER BY ${r.order || 1}, ${k.order || 2};`].filter(Boolean).join('\n');
}
function pageOlap() {
  const c = Object.entries(cuts()), R = LEVELS[olap.rows], C = LEVELS[olap.cols], M = MEASURES[olap.measure];
  const keep = i => c.every(([l, v]) => LEVELS[l].key(i) === v);
  const cells = roll(i => R.key(i) + '|' + C.key(i), keep), rowT = roll(R.key, keep), colT = roll(C.key, keep), all = roll(() => 0, keep).get(0) || ZERO;
  const time = l => l.axis === 'time', by = l => (a, b) => time(l) ? a - b : String(l.label(a)).localeCompare(l.label(b), 'vi');
  const rk = [...rowT.keys()].sort(time(R) ? by(R) : (a, b) => M.get(rowT.get(b)) - M.get(rowT.get(a))), ck = [...colT.keys()].sort(by(C));
  const val = x => x ? M.get(x) : 0, f = nf(M.d), max = Math.max(...[...cells.values()].map(x => Math.abs(val(x))), 1e-9);
  const say = (name, text) => { olap.op = [name, text]; render(); };
  const drill = k => { const from = olap.rows; setCut(from, k); olap.rows = R.down; say('Drill-down', `khoan từ ${R.name.toLowerCase()} "${R.label(k)}" xuống mức ${LEVELS[R.down].name.toLowerCase()}.`); };
  const select = (label, value, options, change) => h('label', {}, label, h('select', { onchange: e => change(e.target.value) }, options.map(([v, t]) => h('option', { value: v, selected: v === value }, t))));
  const levels = Object.entries(LEVELS).map(([k, l]) => [k, `${AXES[l.axis]}: ${l.name}`]);
  const changeAxis = side => v => {
    const other = side === 'rows' ? 'cols' : 'rows';
    if (LEVELS[v].axis === LEVELS[olap[other]].axis) olap[other] = olap[side]; // trùng chiều thì đổi chỗ hai trục
    olap[side] = v; say('Đổi mức phân tích', `${side === 'rows' ? 'dòng' : 'cột'} hiện theo ${LEVELS[v].name.toLowerCase()}.`); };
  const rollUp = () => {
    const to = R.up, slice = to in cuts() ? to : null;
    if (slice) setCut(slice, null);
    olap.rows = to; say('Roll-up', `cuộn từ ${R.name.toLowerCase()} lên mức ${LEVELS[to].name.toLowerCase()}.`);
  };
  const sql = olapSql();
  const copy = h('button', { class: 'toggle', type: 'button', onclick: async () => { try { await navigator.clipboard.writeText(sql); copy.textContent = 'Đã chép'; } catch { getSelection().selectAllChildren($('sql')); copy.textContent = 'Nhấn Ctrl+C'; } } }, 'Chép SQL');
  const cut = Object.keys(LEVELS).filter(l => !c.some(([x]) => x === l) && l !== 'month' && l !== 'district');
  return [h('div', { class: 'grid' },
    h('section', { class: 'card w12' },
      h('div', { class: 'controls' }, select('Dòng', olap.rows, levels, changeAxis('rows')), select('Cột', olap.cols, levels, changeAxis('cols')),
        select('Phép đo', olap.measure, Object.entries(MEASURES).map(([k, m]) => [k, m.name]), v => { olap.measure = v; say('Đổi phép đo', MEASURES[v].name + '.'); }),
        select('Thêm lát cắt (slice)', '', [['', 'Chọn giá trị…'], ...cut.flatMap(l => [...new Set(CM.map((_, i) => i).filter(keep).map(LEVELS[l].key))].sort(by(LEVELS[l])).map(k => [l + '|' + k, `${LEVELS[l].name}: ${LEVELS[l].label(k)}`]))], v => {
          const [l, k] = v.split('|'); setCut(l, LEVELS[l].axis === 'type' ? k : Number(k));
          const n = Object.keys(cuts()).length; say(n > 1 ? 'Dice' : 'Slice', n > 1 ? `đang giới hạn đồng thời ${n} điều kiện.` : `cố định một giá trị của ${LEVELS[l].name.toLowerCase()}.`);
        }),
        h('button', { class: 'ghost', type: 'button', onclick: () => { [olap.rows, olap.cols] = [olap.cols, olap.rows]; say('Pivot', 'đổi chỗ dòng và cột.'); } }, 'Xoay (pivot)'),
        h('button', { class: 'ghost', type: 'button', disabled: !R.up, onclick: rollUp }, 'Cuộn lên (roll-up)')),
      h('div', { class: 'chips' }, h('span', { class: 'op' }, h('b', {}, olap.op[0]), ': ', olap.op[1]),
        c.map(([l, v]) => h('button', { class: 'chip', type: 'button', 'aria-label': `Bỏ điều kiện ${LEVELS[l].name} ${LEVELS[l].label(v)}`, onclick: () => { setCut(l, null); say('Bỏ lát cắt', `không còn giới hạn theo ${LEVELS[l].name.toLowerCase()}.`); } }, `${LEVELS[l].name}: ${LEVELS[l].label(v)} ✕`))),
      rk.length ? h('div', { class: 'scroll pivot', style: 'max-height:520px' }, h('table', { id: 'pivot' },
        h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, `${R.name} \\ ${C.name}`), ck.map(k => h('th', { scope: 'col', class: 'num' }, C.label(k))), h('th', { scope: 'col', class: 'num' }, 'Tổng'))),
        h('tbody', {}, rk.map(r => h('tr', {}, h('th', { scope: 'row' }, R.down ? h('button', { type: 'button', title: `Khoan xuống ${LEVELS[R.down].name.toLowerCase()}`, onclick: () => drill(r) }, R.label(r) + ' ›') : R.label(r)),
          ck.map(k => { const v = val(cells.get(r + '|' + k)), a = Math.max(0, v) / max * .75; return h('td', { class: 'num', style: v ? `background:${shade(a)};color:${inkOn(a)}` : null }, v ? f.format(v) : '–'); }), h('td', { class: 'num total-col' }, f.format(val(rowT.get(r)))))),
          h('tr', { class: 'total' }, h('th', { scope: 'row' }, 'Tổng'), ck.map(k => h('td', { class: 'num' }, f.format(val(colT.get(k))))), h('td', { class: 'num' }, f.format(M.get(all))))))) : empty()),
    h('section', { class: 'card w7' }, h('div', { class: 'card-head' }, h('div', {}, h('h2', {}, 'Câu SQL tương đương trên kho'), h('p', { class: 'desc' }, 'Chạy trên warehouse/bank_dw.sqlite sẽ cho cùng kết quả.')), copy), h('pre', { id: 'sql' }, sql)),
    card('w5', 'Các phép toán OLAP', null, h('ul', { class: 'facts' }, [['Drill-down', 'Bấm tên dòng có dấu ›: năm → quý → tháng, vùng → quận/huyện, chiều tiền → hình thức → mục đích.'], ['Roll-up', 'Bấm "Cuộn lên" để gộp về mức cao hơn.'], ['Slice và dice', 'Thêm một điều kiện là slice, từ hai điều kiện trở lên là dice.'], ['Pivot', 'Bấm "Xoay" để đổi chỗ dòng và cột.']].map(([a, b]) => h('li', {}, h('b', {}, a), h('span', {}, b))))))];
}

// ---------- Kho dữ liệu ----------
const FACTS = { fact_transaction: 'Giao dịch', fact_account_month: 'Snapshot tháng', fact_account_journey: 'Vòng đời tài khoản', fact_loan: 'Khoản vay', fact_standing_order: 'Lệnh định kỳ', fact_card_issue: 'Phát hành thẻ' };
const view = { fact: 'fact_transaction', table: 'fact_transaction' };
function starSchema() {
  const T = DATA.tables, fact = T[view.fact], links = new Map();
  for (const [column, target] of fact.fks) links.set(target, [...(links.get(target) || []), column]);
  const dims = [...links.keys()], box = (t, cls) => {
    const keys = new Set(T[t].fks.map(x => x[0])), cols = T[t].columns, show = cls ? cols : cols.slice(0, 6);
    return h('button', { class: 'ent ' + cls, type: 'button', 'data-t': t, 'aria-pressed': String(view.table === t), onclick: () => { view.table = t; keepScroll(); } }, h('b', {}, t, h('span', {}, int(T[t].rows) + ' dòng')),
      h('ul', {}, show.map(([c], i) => h('li', {}, c, (i === 0 && !(cls && t === 'fact_account_month')) ? h('em', {}, 'PK') : keys.has(c) ? h('em', {}, 'FK') : null)), show.length < cols.length && h('li', {}, `… và ${cols.length - show.length} cột khác`)));
  };
  const half = Math.ceil(dims.length / 2), star = h('div', { class: 'star' }, h('div', { class: 'col' }, dims.slice(0, half).map(d => box(d, ''))), h('div', { class: 'col' }, box(view.fact, 'fact')), h('div', { class: 'col' }, dims.slice(half).map(d => box(d, ''))));
  const svg = s('svg', { 'aria-hidden': 'true' });
  star.prepend(svg);
  new ResizeObserver(() => {
    const o = star.getBoundingClientRect(), f = star.querySelector('.fact').getBoundingClientRect();
    svg.replaceChildren(...dims.map((d, i) => {
      const r = star.querySelector(`[data-t="${d}"]`).getBoundingClientRect(), left = i < half, x1 = (left ? r.right : r.left) - o.left, x2 = (left ? f.left : f.right) - o.left, y1 = r.top + r.height / 2 - o.top, m = (x1 + x2) / 2;
      const side = left ? dims.slice(0, half) : dims.slice(half), y2 = f.top - o.top + f.height * (side.indexOf(d) + 1) / (side.length + 1);
      return s('path', { d: `M${x1} ${y1}C${m} ${y1} ${m} ${y2} ${x2} ${y2}` });
    }));
  }).observe(star);
  return [h('div', { class: 'tabs', role: 'group', 'aria-label': 'Chọn bảng sự kiện' }, Object.entries(FACTS).map(([t, name]) => h('button', { type: 'button', 'aria-pressed': String(t === view.fact), onclick: () => { view.fact = view.table = t; keepScroll(); } }, name))), star];
}
function keepScroll() { const y = scrollY; render(); scrollTo(0, y); }
function pageWarehouse() {
  const T = DATA.tables, q = DATA.quality, passed = q.filter(x => x.status === 'PASS').length, checks = q.filter(x => x.severity === 'ERROR').length, bm = DATA.benchmark.results, steps = DATA.steps.filter(x => x.seconds >= .05);
  const mark = { PASS: '✓ Đạt', FAIL: '✕ Không đạt', NOTE: 'ℹ Ghi nhận' };
  return [
    h('div', { class: 'tiles' }, plain('Dòng dữ liệu nguồn', int(sum(DATA.sources.map(x => x.row_count))), `${DATA.sources.length} tệp CSV`), plain('Bảng fact và dimension', `${Object.keys(FACTS).length} và ${Object.keys(T).filter(t => t.startsWith('dim_')).length}`, 'cùng 1 bảng cầu nối'), plain('Kiểm tra chất lượng', `${passed}/${checks}`, 'quy tắc bắt buộc đạt'), plain('Thời gian ETL', nf(1).format(DATA.batch.seconds) + ' giây', `lần nạp ${DATA.batch.finished_at}`), plain('Dung lượng kho', nf(1).format(DATA.bytes / 2 ** 20) + ' MiB', 'SQLite')),
    h('div', { class: 'grid' },
      card('w12', 'Luồng dữ liệu', null, h('div', { class: 'flow' }, [['Nguồn', '8 tệp CSV, có mã băm SHA-256'], ['Staging', '8 bảng, giữ nguyên chuỗi gốc'], ['Dimension và fact', 'Khóa thay thế, SCD Type 2, 3 kiểu fact'], ['Data mart', 'Bảng tổng hợp, khách hàng 360, đặc trưng học máy'], ['Phân tích', 'Dashboard, OLAP, học máy, báo cáo']].map(([a, b]) => h('div', {}, h('b', {}, a), h('span', {}, b))))),
      card('w12', 'Lược đồ chòm sao sự kiện', 'Sáu bảng fact dùng chung các dimension. Chọn một fact để xem hình sao của nó, bấm vào bảng để xem từ điển cột bên dưới.', starSchema()),
      h('section', { class: 'card w12' }, h('div', { class: 'card-head' }, h('div', {}, h('h2', {}, `Từ điển dữ liệu: ${view.table}`), h('p', { class: 'desc' }, `${int(T[view.table].rows)} dòng`)), h('label', { class: 'pick' }, 'Bảng', h('select', { onchange: e => { view.table = e.target.value; keepScroll(); } }, Object.keys(T).filter(t => T[t].columns.length).map(t => h('option', { value: t, selected: t === view.table }, t))))),
        h('div', { class: 'scroll' }, h('table', {}, h('thead', {}, h('tr', {}, ['Cột', 'Kiểu', 'Ý nghĩa'].map(t => h('th', { scope: 'col' }, t)))), h('tbody', {}, T[view.table].columns.map(([c, k, d]) => h('tr', {}, h('th', { scope: 'row' }, h('code', {}, c)), h('td', {}, k), h('td', {}, d))))))),
      h('section', { class: 'card w12' }, h('div', { class: 'card-head' }, h('div', {}, h('h2', {}, 'Kiểm tra chất lượng dữ liệu'), h('p', { class: 'desc' }, 'Chạy tự động sau mỗi lần nạp. Vi phạm quy tắc bắt buộc thì kho cũ được giữ nguyên.'))),
        h('div', { class: 'scroll' }, h('table', {}, h('thead', {}, h('tr', {}, ['Mã', 'Khía cạnh', 'Quy tắc', 'Số dòng', 'Kết quả', 'Cách xử lý'].map((t, j) => h('th', { scope: 'col', class: j === 3 ? 'num' : null }, t)))), h('tbody', {}, q.map(x => h('tr', {}, h('th', { scope: 'row' }, x.rule_id), h('td', {}, x.dimension), h('td', {}, x.rule_name), h('td', { class: 'num' }, int(x.failed_rows)), h('td', {}, h('span', { class: 'badge ' + x.status }, mark[x.status])), h('td', {}, x.note))))))),
      card('', 'Thời gian từng bước ETL', `Lần nạp ${DATA.batch.batch_id}, giây.`, bars({ rows: steps.map(x => ({ label: x.step_name, value: x.seconds, more: x.rows_affected == null ? [] : [['Dòng', int(x.rows_affected)]] })), fmt: v => nf(2).format(v), name: 'Giây', labelWidth: 190 }), () => ({ head: ['Bước', 'Dòng', 'Giây'], rows: DATA.steps.map(x => [x.step_name, x.rows_affected == null ? '–' : int(x.rows_affected), nf(2).format(x.seconds)]) })),
      card('', 'Cùng một câu hỏi, ba cách tổ chức dữ liệu', `${DATA.benchmark.question}. Mili giây, trung vị ${DATA.benchmark.runs} lần chạy.`, bars({ rows: bm.map(x => ({ label: x.approach, value: x.median_ms })), fmt: int, name: 'Mili giây', labelWidth: 190 }), () => ({ head: ['Cách tổ chức', 'Mili giây'], rows: bm.map(x => [x.approach, nf(1).format(x.median_ms)]) })),
      card('w12', 'Tệp nguồn', 'Mã băm dùng để xác nhận đúng phiên bản dữ liệu.', tableOf({ head: ['Tệp', 'Số dòng', 'SHA-256 (16 ký tự đầu)'], rows: DATA.sources.map(x => [x.file_name, int(x.row_count), h('code', {}, x.sha256.slice(0, 16))]) })))
  ];
}

// ---------- Khung trang ----------
const PAGES = {
  'tong-quan': ['Tổng quan', 'Quy mô và dòng tiền của ngân hàng', pageOverview, 'M4 13h6V4H4zM14 20h6v-9h-6zM4 20h6v-3H4zM14 4v3h6V4z'],
  'dong-tien': ['Dòng tiền', 'Tiền vào, tiền ra theo thời gian, mục đích và địa bàn', pageCash, 'M3 17l6-6 4 4 8-8M15 7h6v6'],
  'khach-hang': ['Khách hàng', 'Chủ tài khoản và mức sở hữu sản phẩm', pageCustomers, 'M16 20v-2a4 4 0 0 0-8 0v2M12 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7M21 20v-1.5a3.5 3.5 0 0 0-3-3.4M3 20v-1.5a3.5 3.5 0 0 1 3-3.4'],
  'tin-dung': ['Tín dụng và thẻ', 'Khoản vay, nợ xấu và phát hành thẻ', pageCredit, 'M3 6h18v12H3zM3 10h18M7 15h4'],
  'hoc-may': ['Học máy', 'Dự báo nợ xấu và phân cụm khách hàng, trên toàn bộ dữ liệu', pageML, 'M4 6a2.5 2.5 0 1 0 5 0 2.5 2.5 0 0 0-5 0M4 18a2.5 2.5 0 1 0 5 0 2.5 2.5 0 0 0-5 0M15 12a2.5 2.5 0 1 0 5 0 2.5 2.5 0 0 0-5 0M9 7.2l6 3.6M9 16.8l6-3.6'],
  'olap': ['Khám phá OLAP', 'Khoan xuống, cuộn lên, cắt lát và xoay khối dữ liệu', pageOlap, 'M12 3l8 4.5v9L12 21l-8-4.5v-9zM12 12l8-4.5M12 12v9M12 12L4 7.5'],
  'kho-du-lieu': ['Kho dữ liệu', 'Lược đồ, chất lượng và quá trình nạp', pageWarehouse, 'M12 8c4.4 0 8-1.3 8-3s-3.6-3-8-3-8 1.3-8 3 3.6 3 8 3zM4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3']
};
const current = () => PAGES[location.hash.slice(1)] ? location.hash.slice(1) : 'tong-quan';
function render() {
  hideTip();
  const id = current(), [title, sub, page] = PAGES[id];
  document.title = `${title} | Kho dữ liệu ngân hàng`;
  $('title').textContent = title; $('subtitle').textContent = sub;
  for (const a of $('nav').children) a.hash === '#' + id ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current');
  $('filters').hidden = id === 'kho-du-lieu' || id === 'hoc-may';
  for (const b of $('years').children) b.setAttribute('aria-pressed', String(b.value === String(state.year ?? '')));
  $('region').value = state.region ?? '';
  $('reset').disabled = state.year == null && state.region == null && !(id === 'olap' && Object.keys(olap.slices).length);
  $('main').replaceChildren(...page());
}
$('nav').append(...Object.entries(PAGES).map(([id, [title, , , icon]]) => h('a', { href: '#' + id }, s('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true' }, s('path', { d: icon })), title)));
$('years').append(...[null, ...YEARS].map(y => h('button', { type: 'button', value: y ?? '', onclick: () => { state.year = y; render(); } }, y ?? 'Tất cả')));
$('region').append(h('option', { value: '' }, 'Tất cả 8 vùng'), ...REGIONS.map((r, i) => h('option', { value: i }, r)));
$('region').onchange = e => { state.region = e.target.value === '' ? null : Number(e.target.value); render(); };
$('reset').onclick = () => { state.year = state.region = null; olap.slices = {}; render(); };
const theme = t => { document.documentElement.dataset.theme = t; };
let saved; try { saved = localStorage.getItem('theme'); } catch { }
theme(saved || (matchMedia('(prefers-color-scheme:dark)').matches ? 'dark' : 'light'));
$('theme').onclick = () => { theme(dark() ? 'light' : 'dark'); try { localStorage.setItem('theme', document.documentElement.dataset.theme); } catch { } render(); };
addEventListener('hashchange', () => { render(); scrollTo(0, 0); });
render();
