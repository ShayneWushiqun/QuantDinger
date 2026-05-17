from __future__ import annotations

import argparse
import html
import json
from datetime import datetime
from pathlib import Path

from app.services.backtest import BacktestService
from app.utils.db import get_db_connection


def _load_run(run_id: int) -> dict:
    with get_db_connection() as db:
        cur = db.cursor()
        cur.execute(
            """
            SELECT id, symbol, market, timeframe, start_date, end_date, result_json
            FROM qd_backtest_runs
            WHERE id = ?
            """,
            (run_id,),
        )
        row = cur.fetchone()
        cur.close()
    if not row:
        raise SystemExit(f"Backtest run {run_id} not found")
    return row


def _pair_trades(raw_trades: list[dict]) -> list[dict]:
    positions = []
    open_trade = None
    for trade in raw_trades:
        trade_type = str(trade.get("type") or "")
        if trade_type.startswith("open_"):
            open_trade = trade
            continue
        if not trade_type.startswith("close_") or not open_trade:
            continue

        side = "LONG" if "long" in str(open_trade.get("type")) else "SHORT"
        positions.append(
            {
                "idx": len(positions) + 1,
                "side": side,
                "entryTime": open_trade.get("time"),
                "exitTime": trade.get("time"),
                "entryPrice": float(open_trade.get("price") or 0),
                "exitPrice": float(trade.get("price") or 0),
                "profit": float(trade.get("profit") or 0),
                "amount": float(trade.get("amount") or open_trade.get("amount") or 0),
                "openType": open_trade.get("type"),
                "closeType": trade.get("type"),
            }
        )
        open_trade = None
    return positions


def _load_candles(run: dict) -> list[dict]:
    service = BacktestService()
    start = datetime.strptime(run["start_date"], "%Y-%m-%d")
    end = datetime.strptime(run["end_date"], "%Y-%m-%d").replace(hour=23, minute=59, second=59)
    df = service._fetch_kline_data(
        run["market"] or "Crypto",
        run["symbol"],
        run["timeframe"],
        start,
        end,
    )
    candles = []
    for ts, row in df.iterrows():
        dt = ts.to_pydatetime() if hasattr(ts, "to_pydatetime") else ts
        candles.append(
            {
                "t": dt.strftime("%Y-%m-%d %H:%M"),
                "o": round(float(row["open"]), 6),
                "h": round(float(row["high"]), 6),
                "l": round(float(row["low"]), 6),
                "c": round(float(row["close"]), 6),
                "v": round(float(row.get("volume", 0) or 0), 6),
            }
        )
    return candles


def _html(run_id: int, run: dict, result: dict, positions: list[dict], candles: list[dict]) -> str:
    summary = {
        "runId": run_id,
        "symbol": run["symbol"],
        "market": run["market"],
        "timeframe": run["timeframe"],
        "startDate": run["start_date"],
        "endDate": run["end_date"],
        "totalReturn": result.get("totalReturn"),
        "totalTrades": result.get("totalTrades"),
        "winRate": result.get("winRate"),
        "maxDrawdown": result.get("maxDrawdown"),
        "profitFactor": result.get("profitFactor"),
    }
    payload = json.dumps(
        {"summary": summary, "candles": candles, "positions": positions},
        ensure_ascii=False,
    )
    symbol = html.escape(str(summary["symbol"]))
    timeframe = html.escape(str(summary["timeframe"]))
    start_date = html.escape(str(summary["startDate"]))
    end_date = html.escape(str(summary["endDate"]))
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Backtest Trade Review - Run {run_id}</title>
<style>
:root {{ color-scheme: dark; --bg:#111; --panel:#1a1a1a; --line:#333; --text:#ddd; --muted:#999; --green:#2dd36f; --red:#ff4d57; --blue:#4da3ff; }}
* {{ box-sizing: border-box; }}
body {{ margin:0; background:var(--bg); color:var(--text); font:14px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif; }}
header {{ padding:14px 18px; border-bottom:1px solid var(--line); display:flex; gap:18px; align-items:center; flex-wrap:wrap; }}
header h1 {{ font-size:18px; margin:0; }}
.metric {{ color:var(--muted); }} .metric b {{ color:var(--text); }}
main {{ display:grid; grid-template-columns: 420px 1fr; min-height:calc(100vh - 58px); }}
aside {{ border-right:1px solid var(--line); background:var(--panel); overflow:auto; max-height:calc(100vh - 58px); }}
.toolbar {{ position:sticky; top:0; background:var(--panel); border-bottom:1px solid var(--line); padding:10px; z-index:2; display:flex; gap:8px; }}
input, select, button {{ background:#111; color:var(--text); border:1px solid #444; border-radius:4px; padding:7px 9px; }}
button {{ cursor:pointer; }} button:hover {{ border-color:var(--blue); }}
table {{ width:100%; border-collapse:collapse; }}
th, td {{ padding:8px 10px; border-bottom:1px solid #2a2a2a; text-align:left; white-space:nowrap; }}
th {{ position:sticky; top:49px; background:#202020; z-index:1; color:#bbb; }}
tr {{ cursor:pointer; }} tr:hover, tr.active {{ background:#263142; }}
.long {{ color:var(--green); font-weight:700; }} .short {{ color:var(--red); font-weight:700; }}
.profit {{ color:var(--green); }} .loss {{ color:var(--red); }}
section {{ display:flex; flex-direction:column; min-width:0; }}
.chartbar {{ padding:10px 14px; border-bottom:1px solid var(--line); display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap; }}
#selectedInfo {{ color:#cfcfcf; }}
canvas {{ width:100%; height:calc(100vh - 126px); display:block; background:#0f0f0f; cursor:grab; }}
canvas.dragging {{ cursor:grabbing; }}
.hint {{ color:var(--muted); font-size:12px; }}
</style>
</head>
<body>
<header>
  <h1>交易复盘映射 Run {run_id}</h1>
  <span class="metric">标的 <b>{symbol}</b></span>
  <span class="metric">周期 <b>{timeframe}</b></span>
  <span class="metric">区间 <b>{start_date} ~ {end_date}</b></span>
  <span class="metric">收益 <b>{summary.get("totalReturn")}%</b></span>
  <span class="metric">胜率 <b>{summary.get("winRate")}%</b></span>
  <span class="metric">回撤 <b>{summary.get("maxDrawdown")}%</b></span>
</header>
<main>
  <aside>
    <div class="toolbar">
      <input id="filter" placeholder="筛选: 序号/方向/日期" />
      <select id="outcome"><option value="all">全部</option><option value="win">只看盈利</option><option value="loss">只看亏损</option></select>
    </div>
    <table>
      <thead><tr><th>#</th><th>方向</th><th>入场(北京时间)</th><th>出场</th><th>盈亏</th></tr></thead>
      <tbody id="tradeRows"></tbody>
    </table>
  </aside>
  <section>
    <div class="chartbar">
      <div id="selectedInfo">点击左侧任意交易，右侧会自动缩放到入场/出场附近。</div>
      <div>
        <button id="prevBtn">上一笔</button>
        <button id="nextBtn">下一笔</button>
        <button id="zoomInBtn">放大</button>
        <button id="zoomOutBtn">缩小</button>
        <button id="resetBtn">重置上下文</button>
        <select id="contextBars">
          <option value="96">前后 1 天</option>
          <option value="192" selected>前后 2 天</option>
          <option value="384">前后 4 天</option>
          <option value="all">全区间</option>
        </select>
      </div>
      <div class="hint">滚轮缩放，拖动平移。绿色/红色竖线分别是入场和出场；底部柱子是成交量；时间显示为北京时间。</div>
    </div>
    <canvas id="chart"></canvas>
  </section>
</main>
<script id="payload" type="application/json">{payload}</script>
<script>
const data = JSON.parse(document.getElementById('payload').textContent);
const candles = data.candles;
const positions = data.positions;
const byTime = new Map(candles.map((c, i) => [c.t, i]));
const canvas = document.getElementById('chart');
const ctx = canvas.getContext('2d');
let selected = 0;
let visible = [0, Math.min(candles.length - 1, 180)];
let dragStart = null;

function utcToBj(t) {{
  const d = new Date(t.replace(' ', 'T') + ':00Z');
  const z = new Date(d.getTime() + 8 * 3600 * 1000);
  return z.getUTCFullYear() + '/' + String(z.getUTCMonth()+1).padStart(2,'0') + '/' + String(z.getUTCDate()).padStart(2,'0') + ' ' + String(z.getUTCHours()).padStart(2,'0') + ':' + String(z.getUTCMinutes()).padStart(2,'0');
}}
function fmt(n, digits=2) {{ return Number(n || 0).toLocaleString(undefined, {{maximumFractionDigits: digits, minimumFractionDigits: digits}}); }}
function resizeCanvas() {{
  const rect = canvas.getBoundingClientRect();
  const dpr = window.devicePixelRatio || 1;
  canvas.width = Math.max(300, Math.floor(rect.width * dpr));
  canvas.height = Math.max(300, Math.floor(rect.height * dpr));
  ctx.setTransform(dpr,0,0,dpr,0,0);
  draw();
}}
function candleIndex(t) {{
  if (byTime.has(t)) return byTime.get(t);
  const target = new Date(t.replace(' ', 'T') + ':00Z').getTime();
  let best = 0, bestDiff = Infinity;
  for (let i = 0; i < candles.length; i++) {{
    const diff = Math.abs(new Date(candles[i].t.replace(' ', 'T') + ':00Z').getTime() - target);
    if (diff < bestDiff) {{ best = i; bestDiff = diff; }}
  }}
  return best;
}}
function clampVisible(start, end) {{
  const minBars = 12;
  let s = Math.round(start);
  let e = Math.round(end);
  if (e - s + 1 < minBars) {{
    const mid = Math.round((s + e) / 2);
    s = mid - Math.floor(minBars / 2);
    e = s + minBars - 1;
  }}
  if (s < 0) {{ e -= s; s = 0; }}
  if (e >= candles.length) {{ s -= e - candles.length + 1; e = candles.length - 1; }}
  s = Math.max(0, s);
  e = Math.max(s, Math.min(candles.length - 1, e));
  visible = [s, e];
}}
function focusSelected() {{
  const p = positions[selected];
  if (!p) return;
  const a = candleIndex(p.entryTime), b = candleIndex(p.exitTime);
  const context = document.getElementById('contextBars').value;
  if (context === 'all') {{
    visible = [0, candles.length - 1];
  }} else {{
    const pad = Number(context || 192);
    clampVisible(Math.min(a,b) - pad, Math.max(a,b) + pad);
  }}
  draw();
}}
function zoomAt(ratio, anchorRatio=0.5) {{
  const [s, e] = visible;
  const count = e - s + 1;
  const newCount = Math.max(12, Math.min(candles.length, count * ratio));
  const anchor = s + count * anchorRatio;
  const ns = anchor - newCount * anchorRatio;
  clampVisible(ns, ns + newCount - 1);
  draw();
}}
function panBars(deltaBars) {{
  clampVisible(visible[0] + deltaBars, visible[1] + deltaBars);
  draw();
}}
function setSelected(idx) {{
  selected = Math.max(0, Math.min(positions.length - 1, idx));
  const p = positions[selected];
  document.querySelectorAll('tbody tr').forEach((tr) => tr.classList.toggle('active', Number(tr.dataset.idx) === selected));
  document.getElementById('selectedInfo').textContent = `#${{p.idx}} ${{p.side}} | 入场 ${{utcToBj(p.entryTime)}} @ ${{fmt(p.entryPrice, 4)}} | 出场 ${{utcToBj(p.exitTime)}} @ ${{fmt(p.exitPrice, 4)}} | 盈亏 ${{fmt(p.profit, 2)}}`;
  const row = document.querySelector(`tr[data-idx="${{selected}}"]`);
  if (row) row.scrollIntoView({{block:'nearest'}});
  focusSelected();
}}
function renderRows() {{
  const q = document.getElementById('filter').value.trim().toLowerCase();
  const outcome = document.getElementById('outcome').value;
  const tbody = document.getElementById('tradeRows');
  tbody.innerHTML = '';
  positions.forEach((p, i) => {{
    if (outcome === 'win' && p.profit <= 0) return;
    if (outcome === 'loss' && p.profit >= 0) return;
    const hay = `${{p.idx}} ${{p.side}} ${{utcToBj(p.entryTime)}} ${{utcToBj(p.exitTime)}}`.toLowerCase();
    if (q && !hay.includes(q)) return;
    const tr = document.createElement('tr');
    tr.dataset.idx = i;
    tr.innerHTML = `<td>${{p.idx}}</td><td class="${{p.side === 'LONG' ? 'long' : 'short'}}">${{p.side}}</td><td>${{utcToBj(p.entryTime)}}</td><td>${{utcToBj(p.exitTime)}}</td><td class="${{p.profit >= 0 ? 'profit' : 'loss'}}">${{fmt(p.profit,2)}}</td>`;
    tr.onclick = () => setSelected(i);
    tbody.appendChild(tr);
  }});
}}
function drawLine(x, color, label) {{
  const h = canvas.getBoundingClientRect().height, top = 16, bottom = h - 28;
  ctx.strokeStyle = color; ctx.lineWidth = 2;
  ctx.beginPath(); ctx.moveTo(x, top); ctx.lineTo(x, bottom); ctx.stroke();
  ctx.fillStyle = color; ctx.font = '12px sans-serif'; ctx.fillText(label, x + 4, top + 14);
}}
function draw() {{
  const rect = canvas.getBoundingClientRect();
  const w = rect.width, h = rect.height;
  ctx.clearRect(0,0,w,h);
  if (!candles.length) return;
  const [s,e] = visible;
  const subset = candles.slice(s, e + 1);
  const top = 16, priceBottom = Math.max(160, h - 112), volTop = priceBottom + 18, bottom = h - 30, left = 58, right = w - 74;
  const hi = Math.max(...subset.map(c => c.h));
  const lo = Math.min(...subset.map(c => c.l));
  const maxVol = Math.max(1, ...subset.map(c => c.v || 0));
  const y = price => priceBottom - (price - lo) / Math.max(1e-9, hi - lo) * (priceBottom - top);
  const vy = vol => bottom - (vol / maxVol) * (bottom - volTop);
  ctx.fillStyle = '#0f0f0f'; ctx.fillRect(0,0,w,h);
  ctx.strokeStyle = '#242424'; ctx.lineWidth = 1;
  ctx.font = '11px sans-serif'; ctx.fillStyle = '#aaa';
  for (let k=0;k<=5;k++) {{
    const py = top + (priceBottom-top)*k/5;
    ctx.beginPath(); ctx.moveTo(left, py); ctx.lineTo(right, py); ctx.stroke();
    const price = hi - (hi-lo)*k/5;
    ctx.fillText(fmt(price, 1), right + 8, py + 4);
  }}
  ctx.strokeStyle = '#303030';
  ctx.beginPath(); ctx.moveTo(left, volTop); ctx.lineTo(right, volTop); ctx.stroke();
  const n = subset.length;
  const step = Math.max(2, (right - left) / Math.max(1, n));
  const bodyW = Math.max(1, Math.min(8, step * 0.62));
  subset.forEach((c, j) => {{
    const x = left + j * step + step/2;
    const up = c.c >= c.o;
    ctx.strokeStyle = up ? '#16c784' : '#ea3943';
    ctx.fillStyle = ctx.strokeStyle;
    ctx.beginPath(); ctx.moveTo(x, y(c.h)); ctx.lineTo(x, y(c.l)); ctx.stroke();
    const y1 = y(c.o), y2 = y(c.c);
    ctx.fillRect(x - bodyW/2, Math.min(y1,y2), bodyW, Math.max(1, Math.abs(y2-y1)));
    ctx.globalAlpha = 0.35;
    ctx.fillRect(x - bodyW/2, vy(c.v || 0), bodyW, Math.max(1, bottom - vy(c.v || 0)));
    ctx.globalAlpha = 1;
  }});
  const p = positions[selected];
  if (p) {{
    const ai = candleIndex(p.entryTime), bi = candleIndex(p.exitTime);
    if (ai >= s && ai <= e) drawLine(left + (ai - s) * step + step/2, '#2dd36f', 'ENTRY');
    if (bi >= s && bi <= e) drawLine(left + (bi - s) * step + step/2, '#ff4d57', 'EXIT');
  }}
  ctx.fillStyle = '#999'; ctx.font = '11px sans-serif';
  ctx.fillText(utcToBj(candles[s].t), left, h - 10);
  ctx.fillText(utcToBj(candles[e].t), Math.max(left, right - 140), h - 10);
  ctx.fillText(`${{e - s + 1}} bars`, right - 50, top + 14);
}}

document.getElementById('filter').oninput = renderRows;
document.getElementById('outcome').onchange = renderRows;
document.getElementById('prevBtn').onclick = () => setSelected(selected - 1);
document.getElementById('nextBtn').onclick = () => setSelected(selected + 1);
document.getElementById('zoomInBtn').onclick = () => zoomAt(0.65);
document.getElementById('zoomOutBtn').onclick = () => zoomAt(1.55);
document.getElementById('resetBtn').onclick = focusSelected;
document.getElementById('contextBars').onchange = focusSelected;
canvas.addEventListener('wheel', (event) => {{
  event.preventDefault();
  const rect = canvas.getBoundingClientRect();
  const anchorRatio = Math.max(0, Math.min(1, (event.clientX - rect.left - 58) / Math.max(1, rect.width - 132)));
  zoomAt(event.deltaY < 0 ? 0.8 : 1.25, anchorRatio);
}}, {{ passive: false }});
canvas.addEventListener('mousedown', (event) => {{
  canvas.classList.add('dragging');
  dragStart = {{ x: event.clientX, visible: [...visible] }};
}});
window.addEventListener('mouseup', () => {{
  canvas.classList.remove('dragging');
  dragStart = null;
}});
window.addEventListener('mousemove', (event) => {{
  if (!dragStart) return;
  const rect = canvas.getBoundingClientRect();
  const bars = dragStart.visible[1] - dragStart.visible[0] + 1;
  const pxPerBar = Math.max(1, (rect.width - 132) / bars);
  const delta = Math.round((dragStart.x - event.clientX) / pxPerBar);
  visible = [...dragStart.visible];
  panBars(delta);
}});
window.addEventListener('resize', resizeCanvas);
renderRows(); resizeCanvas(); setSelected(0);
</script>
</body>
</html>"""


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", type=int, required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    run = _load_run(args.run_id)
    result = json.loads(run["result_json"])
    positions = _pair_trades(result.get("trades") or [])
    candles = _load_candles(run)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(_html(args.run_id, run, result, positions, candles), encoding="utf-8")
    print(f"wrote {out_path} positions={len(positions)} candles={len(candles)}")


if __name__ == "__main__":
    main()
