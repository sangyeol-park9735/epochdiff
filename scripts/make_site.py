"""Build docs/index.html and one report per recorded case, from the snapshots in tests/data and the audit CSVs."""
import csv
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from epochdiff.explain import explain, pct  # noqa: E402
from epochdiff.page import page  # noqa: E402
from epochdiff.snapshot import Snapshot  # noqa: E402

CASES = [("sn1_9786275", "sn1_9786374", 182), ("sn51_9784856", "sn51_9785216", 7),
         ("sn19_9730529", "sn19_9737729", 93), ("sn51_9785576", "sn51_9785936", 210)]
REPO = "https://github.com/sangyeol-park9735/epochdiff"


def audit(name):
    with open(ROOT / "docs" / name, newline="") as f:
        rows = [r for r in csv.DictReader(f) if not r["note"]]
    return (len(rows), sum(r["max_error_u16"] == "0" for r in rows), sum(int(r["uids"]) for r in rows), sum(int(r["uids_that_differ"]) for r in rows),
            min(int(r["epoch_block"]) for r in rows), max(int(r["epoch_block"]) for r in rows))


rows = ""
(ROOT / "docs/examples").mkdir(exist_ok=True)
for x, y, uid in CASES:
    r = explain(Snapshot.load(ROOT / f"tests/data/{x}.json.gz"), Snapshot.load(ROOT / f"tests/data/{y}.json.gz"), uid)
    file = f"examples/sn{r.netuid}_uid{uid}.html"
    (ROOT / "docs" / file).write_text(page(r), encoding="utf8")
    rows += (f'<a class="case" href="{file}"><span class="fall">{pct(r.before)} <i>to</i> {pct(r.after)}</span>'
             f'<span><b>UID {uid}, subnet {r.netuid}</b><br>{escape(r.verdict)}</span></a>')
    print(r.netuid, uid, r.verdict)

audits = "".join(f'<tr><td>{a[4]:,} to {a[5]:,}</td><td class="n">{a[1]} of {a[0]}</td><td class="n">{a[2]:,}</td><td class="n">{a[3]}</td></tr>'
                 for a in (audit("audit_latest.csv"), audit("audit_week_earlier.csv")))
(ROOT / "docs/index.html").write_text(f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Epochdiff</title><style>
:root{{--ink:#1b2430;--soft:#5d6878;--line:#dfe4ea;--bg:#f6f8f7;--down:#b42318}}*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 "Segoe UI",system-ui,sans-serif}}main{{max-width:980px;margin:0 auto;padding:48px 28px 80px}}
h1{{font-size:clamp(30px,4.4vw,46px);line-height:1.1;letter-spacing:-.02em;margin:0 0 14px}}p{{max-width:66ch;margin:0 0 12px}}h2{{font-size:20px;margin:52px 0 12px}}
.lead{{font-size:19px}}.case{{display:grid;grid-template-columns:250px 1fr;gap:22px;padding:20px 22px;margin:0 0 10px;background:#fff;border-radius:10px;color:inherit;text-decoration:none}}
.case:hover{{box-shadow:inset 0 0 0 2px var(--ink)}}.case:focus-visible{{outline:3px solid #8fb6a6}}.fall{{font-size:21px;font-weight:600;color:var(--down);font-variant-numeric:tabular-nums}}.fall i{{font-style:normal;font-weight:400;color:var(--soft);font-size:16px}}
pre{{background:#1b2430;color:#e9eef2;border-radius:10px;padding:18px 20px;overflow:auto;font-size:14px}}table{{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}}
td,th{{padding:9px 10px;border-bottom:1px solid var(--line);text-align:left}}th{{font-weight:500;color:var(--soft);font-size:14px}}.n{{text-align:right}}a{{color:#0b5d4a}}
@media(max-width:680px){{.case{{grid-template-columns:1fr;gap:6px}}main{{padding:28px 16px}}}}</style><main>
<h1>Your incentive dropped. This is why.</h1>
<p class="lead">Epochdiff takes two epochs of a Bittensor subnet and splits the change in one miner's incentive into named causes. The causes add up to the whole change.</p>
<pre>pip install git+{REPO}
epochdiff explain 1 182 --at 9786374 --html why.html</pre>
<h2>Four real falls on mainnet</h2>{rows}
<h2>It gets the last digit right</h2>
<p>An explanation is only as good as the sum behind it. Epochdiff repeats the chain's own fixed-point arithmetic, and we compared it with what the chain stored. The older run covers 122 subnets, because the public archive node limits how much history one user may read.</p>
<table><tr><th>epochs in blocks</th><th class="n">subnets exact</th><th class="n">uids checked</th><th class="n">uids that differ</th></tr>{audits}</table>
<p style="margin-top:12px">The four differ by 1/65535 each, all on subnet 13.</p>
<p style="margin-top:14px"><a href="{REPO}">Code, tests and method</a></p></main></html>""", encoding="utf8")
