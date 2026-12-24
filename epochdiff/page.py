"""One self-contained HTML page per report. No network, no libraries, opens from disk."""
from __future__ import annotations

import json
from html import escape

from .explain import Report, pct

CSS = """
:root{--ink:#1b2430;--soft:#5d6878;--line:#dfe4ea;--down:#b42318;--up:#067647;--bg:#f6f8f7}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 "Segoe UI",system-ui,sans-serif}
main{max-width:980px;margin:0 auto;padding:44px 28px 70px}h1{font-size:32px;line-height:1.2;letter-spacing:-.015em;margin:0 0 12px}
.lead{font-size:19px;margin:0 0 8px;max-width:64ch}.soft{color:var(--soft);font-size:14px}h2{font-size:18px;margin:40px 0 10px}
.what{display:flex;align-items:baseline;gap:14px;background:#fff;border-radius:10px;padding:14px 20px;margin:26px 0 0}
.what b{font-size:34px;letter-spacing:-.02em;font-variant-numeric:tabular-nums;min-width:4.6em}
table{border-collapse:collapse;width:100%}td,th{padding:9px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:middle}
th{font-size:13px;color:var(--soft);font-weight:500}.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.bar{width:210px}.down{color:var(--down)}.up{color:var(--up)}tr.sum td{border-bottom:0;font-weight:600}
tr.gone td{color:#98a2b0;text-decoration:line-through}tr.gone td:first-child,tr.gone td:last-child{text-decoration:none}tr.gone svg{opacity:.25}
button{font:inherit;font-size:14px;font-weight:600;border:1.5px solid #aeb8c4;background:#fff;border-radius:6px;padding:4px 12px;cursor:pointer;min-width:5.2em}
button:hover{border-color:var(--ink)}button:focus-visible{outline:3px solid #8fb6a6;outline-offset:1px}button[aria-pressed=true]{background:var(--ink);border-color:var(--ink);color:#fff}
.scroll{overflow-x:auto}@media(max-width:640px){main{padding:26px 16px}.bar{display:none}.what{flex-wrap:wrap}}
"""

JS = """
const T=%s;let mask=T.length-1;const out=document.querySelector('#now'),say=document.querySelector('#say');
document.querySelectorAll('[data-i]').forEach(b=>b.onclick=()=>{mask^=1<<b.dataset.i;const off=!(mask>>b.dataset.i&1);
b.setAttribute('aria-pressed',off);b.textContent=off?'undone':'undo';b.closest('tr').classList.toggle('gone',off);
out.textContent=(100*T[mask]).toFixed(3)+'%%';say.textContent=mask===T.length-1?'is what you earn now.':'is what you would earn without the causes crossed out.'});
"""


def _bar(share: float, top: float) -> str:
    w = 100 * abs(share) / top if top else 0
    x, colour = (100 - w, "#b42318") if share < 0 else (100, "#067647")
    return (f'<svg width="200" height="14" role="img" aria-label="{100 * share:+.3f} points"><line x1="100" x2="100" y1="0" y2="14" '
            f'stroke="#c5cad3"/><rect x="{x:.1f}" y="2" width="{max(w, .6):.1f}" height="10" fill="{colour}"/></svg>')


def _history(points: list[tuple[int, int]], e0: int, e1: int) -> str:
    if not points or len(points) < 3:
        return ""
    hi = max(v for _, v in points) or 1
    x = lambda i: 20 + i * 860 / (len(points) - 1)  # noqa: E731
    y = lambda v: 130 - 110 * v / hi  # noqa: E731
    path = " ".join(f"{'M' if i == 0 else 'L'}{x(i):.1f},{y(v):.1f}" for i, (_, v) in enumerate(points))
    marks = "".join(f'<circle cx="{x(i):.1f}" cy="{y(v):.1f}" r="5" fill="#b42318"/>' for i, (e, v) in enumerate(points) if e in (e0, e1))
    return (f'<h2>The last {len(points)} epochs</h2><svg viewBox="0 0 900 150" width="100%" role="img" aria-label="incentive history">'
            f'<line x1="20" x2="880" y1="130" y2="130" stroke="#c5cad3"/><path d="{path}" fill="none" stroke="#1b2430" stroke-width="2"/>{marks}</svg>'
            f'<p class="soft">Top of the chart: {pct(hi / 65535)}. The two marked epochs are the ones explained here.</p>')


def page(r: Report, history=None) -> str:
    way = "did not move" if abs(r.change) < 0.5 / 65535 else f"{'fell' if r.change < 0 else 'rose'} from {pct(r.before)} to {pct(r.after)}"
    top = max((abs(c.share) for c in r.causes), default=0)
    tone = lambda v: "down" if v < 0 else "up"  # noqa: E731
    causes = "".join(
        f'<tr><td class="bar">{_bar(c.share, top)}</td><td class="n {tone(c.share)}">{100 * c.share:+.3f}</td>'
        f'<td>{escape(c.text)}</td><td class="n"><button data-i="{i}" aria-pressed="false">undo</button></td></tr>' for i, c in enumerate(r.main))
    rest = r.causes[len(r.main):]
    if rest:
        causes += (f'<tr><td class="bar"></td><td class="n">{100 * sum(c.share for c in rest):+.3f}</td>'
                   f'<td class="soft">{len(rest)} smaller cause{"s" if len(rest) > 1 else ""}, under 0.001 points each</td><td></td></tr>')
    votes = "".join(
        f'<tr><td>{v["validator"]}</td><td class="n">{100 * v["power_after"]:.2f}%</td><td class="n">{pct(v["score_before"])}</td>'
        f'<td class="n">{pct(v["score_after"])}</td><td>{"cut down to consensus" if v["clipped"] else ""}</td></tr>'
        for v in r.votes if v["power_after"] > 0 or v["power_before"] > 0)
    proof = "matches the chain digit for digit in both epochs" if max(r.audit) == 0 else f"is off by up to {max(r.audit)}/65535"
    table = json.dumps([round(v, 7) for v in r.table] or [r.after], separators=(",", ":"))
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>UID {r.uid} on subnet {r.netuid}</title><style>{CSS}</style><main>
<h1>UID {r.uid} on subnet {r.netuid} {way}</h1>
<p class="lead">{escape(r.verdict)}</p>
<p class="soft">Epochs {r.epoch_a} and {r.epoch_b}. The recomputation {proof}.</p>
<p class="what" aria-live="polite"><b id="now">{pct(r.after)}</b><span id="say">is what you earn now.</span></p>
<h2>What moved it</h2><div class="scroll"><table><tr><th class="bar"></th><th class="n">points</th><th>cause</th><th></th></tr>{causes}
<tr class="sum"><td class="bar"></td><td class="n">{100 * sum(c.share for c in r.causes):+.3f}</td><td>total change</td><td></td></tr></table></div>
{_history(history or [], r.epoch_a, r.epoch_b)}
<h2>Who votes, and what they gave you</h2><div class="scroll"><table><tr><th>validator</th><th class="n">vote</th><th class="n">then</th><th class="n">now</th><th></th></tr>{votes}</table></div>
<p class="soft">Agreed score: {pct(r.consensus_a)} then, {pct(r.consensus_b)} now.</p></main><script>{JS % table}</script></html>"""
