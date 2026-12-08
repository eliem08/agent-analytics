"""One-file HTML report of AI agent traffic: no JavaScript, works offline, every log value escaped."""

from __future__ import annotations

import html
from datetime import datetime, timezone

E = html.escape
INTENT_COLORS = {"training": "#6d5bd0", "search": "#2f80ed", "user": "#1f9d6b", "?": "#7a8594"}


def render(rep: dict, title: str = "AI agent traffic") -> str:
    total = rep["total_hits"] or 1
    cards = [
        ("Requests", f"{rep['total_hits']:,}"),
        ("From AI agents", f"{rep['agent_hits']:,} ({rep['agent_share']:.1%})"),
        ("From people and other software", f"{rep['human_hits']:,}"),
        ("Agents seen", f"{len(rep['agents']):,}"),
    ]
    parts = [
        '<div class="cards">'
        + "".join(f'<div class="card"><div class="k">{k}</div><div class="v">{v}</div></div>' for k, v in cards)
        + "</div>"
    ]
    if rep["by_intent"]:
        most = max(rep["by_intent"].values())
        rows = "".join(
            f'<div class="bar"><span>{E("unknown" if i == "?" else str(i))}</span><div class="track"><i style="width:{n / most * 100:.1f}%;'
            f'background:{INTENT_COLORS.get(i, "#7a8594")}"></i></div><b>{n:,}</b></div>'
            for i, n in sorted(rep["by_intent"].items(), key=lambda kv: -kv[1])
        )
        parts.append(
            f"<h2>Why they came</h2><p class=sub>Training crawlers copy pages for model training; search agents "
            f"index pages for answers; user agents fetch a page because a person just asked.</p>{rows}"
        )
    if rep["spoof_suspects"]:
        items = "".join(
            f"<li>{E(ip)} claimed to be {', '.join(E(n) for n in names)}</li>"
            for ip, names in rep["spoof_suspects"].items()
        )
        parts.append(
            f"<h2>Likely impostors</h2><p class=sub>One address using several vendors' bot names is "
            f'almost certainly not those bots.</p><ul class="warn">{items}</ul>'
        )
    body = []
    for a in rep["agents"]:
        top = ", ".join(f"{E(p)} ({n:,})" for p, n in a["top_paths"][:4])
        errs = ", ".join(f"{E(p)} ×{n}" for p, n in a["error_paths"][:3]) or "none"
        special = ", ".join(f"{E(k)} ×{v}" for k, v in a["special_files"].items()) or "-"
        body.append(
            f"<tr><td><b>{E(a['name'])}</b><br><span class=sub>{E(a['operator'])}</span></td><td>{E(a['intent'])}</td>"
            f"<td class=n>{a['hits']:,}</td><td class=n>{a['hits'] / total:.1%}</td><td>{top}</td><td>{errs}</td>"
            f"<td>{special}</td></tr>"
        )
    if body:
        parts.append(
            "<h2>Each agent</h2><div class=scroll><table><tr><th>Agent</th><th>Intent</th><th class=n>Requests</th>"
            "<th class=n>Share</th><th>Most fetched</th><th>Errors it hit</th><th>robots / llms.txt</th></tr>"
            + "".join(body)
            + "</table></div>"
        )
    else:
        parts.append("<p>No AI agents in these logs.</p>")
    if rep.get("unparsed_lines"):
        parts.append(
            f"<p class=sub>{rep['unparsed_lines']:,} log lines were not in a recognised format and were skipped.</p>"
        )
    made = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{E(title)}</title><style>
:root{{--bg:#fff;--fg:#1d2330;--mute:#6b7380;--line:#e4e7ec;--card:#f6f7f9;--track:#eef0f3}}
@media (prefers-color-scheme:dark){{:root{{--bg:#12151b;--fg:#e6e9ef;--mute:#98a1ae;--line:#2a303a;--card:#1a1e26;--track:#222833}}}}
body{{margin:0;background:var(--bg);color:var(--fg);font:14px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}}
main{{max-width:1100px;margin:0 auto;padding:24px 16px 48px}}h1{{font-size:22px;margin:0 0 4px}}h2{{font-size:16px;margin:28px 0 8px}}
.sub{{color:var(--mute);font-size:12.5px}}.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin-top:16px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:12px}}.k{{color:var(--mute);font-size:12px}}
.v{{font-size:19px;font-weight:600;font-variant-numeric:tabular-nums}}
.bar{{display:grid;grid-template-columns:110px 1fr 70px;gap:8px;align-items:center;margin:4px 0}}.bar b{{text-align:right}}
.track{{height:10px;background:var(--track);border-radius:3px}}.track i{{display:block;height:100%;border-radius:3px}}
.warn{{color:#c0392b}}.scroll{{overflow-x:auto}}table{{border-collapse:collapse;width:100%}}
th,td{{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line);vertical-align:top}}th{{color:var(--mute);font-weight:500}}
.n{{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}}</style></head>
<body><main><h1>{E(title)}</h1><div class=sub>Generated {made} by agent-analytics. User agents are self-declared.</div>
{"".join(parts)}</main></body></html>
"""
