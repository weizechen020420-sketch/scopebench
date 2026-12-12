"""Standalone reviewer dashboard. Dataset strings are always escaped as text."""
from html import escape

NAMES = dict(regressed="新增错误", miss="持续错误", fixed="修复", stable="保持正确")
STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f5f5ef;color:#1b302c;font:15px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
main{max-width:1120px;margin:auto;padding:36px 24px}header,nav,summary,.row{display:flex;gap:12px;align-items:center;justify-content:space-between}
header{border-bottom:1px solid #cdd5ca;padding-bottom:15px}header strong{font:700 20px ui-monospace,monospace;letter-spacing:-.6px}
header strong:before{content:'◩';color:#0c7960;margin-right:10px}h1{margin:28px 0 0;font-size:clamp(25px,4vw,38px);letter-spacing:-1px}
p{margin:3px 0 14px}small,.hint{color:#566963;font-size:13px}.metrics,.sides{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}
.metric{padding:20px;border-radius:12px;background:#fff;border:1px solid #d9ded5}.metric b{display:block;font:600 30px/1.5 ui-monospace,monospace;color:#006853}
.metric.warn b{color:#af402a}.track{position:relative;height:5px;background:#e1e6de;border-radius:4px;margin:10px 0}.track i{display:block;background:#128169;height:100%;border-radius:4px}
.warn .track i{background:#c2563e}nav{margin:26px 0 14px;flex-wrap:wrap;justify-content:flex-start;gap:6px}
input,button{font:inherit;font-size:14px;color:inherit;background:white;border:1px solid #cad4c9;padding:7px 13px;border-radius:7px}
input{margin-left:auto;max-width:100%}button,summary{cursor:pointer}button[aria-pressed=true]{background:#173f36;color:#fff}
details{background:#fff;border:1px solid #dbe2da;margin-bottom:7px;border-radius:10px;overflow-wrap:anywhere}
summary{display:grid;grid-template-columns:55px minmax(0,1fr) minmax(120px,.64fr) 86px 15px;padding:15px 18px;list-style:none}
summary::-webkit-details-marker{display:none}summary:after{content:'+';font-size:18px}details[open] summary:after{content:'−'}
code{font:14px ui-monospace,monospace;color:#33534c}summary strong{font-size:16px}summary small{display:block}
mark{background:#edf1ed;color:#475d54;font-size:13px;text-align:center;padding:3px 8px;border-radius:5px}
.regressed mark,.miss mark{background:#ffebe4;color:#a33820}.fixed mark{background:#d9f5ea;color:#006449}
.sides{grid-template-columns:1fr 1fr;padding:0 18px 16px}.panel{background:#f4f6f2;padding:15px;border-radius:7px;min-width:0}
.panel h3{font-size:14px;margin:0 0 5px}.hit{border-top:1px solid #d5ded2;margin-top:11px;padding-top:10px;font-size:14px}
.hit p{margin:3px 0}.meta{padding:0 18px 14px}.hint{margin-top:12px}footer{margin-top:28px;color:#52695e}
@media(max-width:760px){.metrics{grid-template-columns:1fr 1fr}.sides{grid-template-columns:1fr}main{padding:20px 12px}
summary{grid-template-columns:1fr auto 14px;gap:5px;padding:12px}summary>code:first-child{display:none}summary>.path{grid-row:2}
.metric{padding:12px}.metric b{font-size:24px}input{margin:0;width:100%}header{flex-wrap:wrap}}
"""
SCRIPT = """
const cards = [...document.querySelectorAll("details")];
let kind = "all";
const field = document.querySelector("input");
function filter(){
  let count = 0;
  for(const card of cards){
    const matches = kind==="all" || card.classList.contains(kind);
    card.hidden = !matches || !card.textContent.toLowerCase().includes(field.value.toLowerCase().trim());
    if(!card.hidden) count++;
  }
  document.getElementById("count").textContent = count + " 条";
}
document.querySelectorAll("button").forEach(button=>button.onclick=()=>{
  kind=button.dataset.kind;
  document.querySelectorAll("button").forEach(b=>b.setAttribute("aria-pressed", String(b===button)));
  filter();
});
field.oninput = filter;
filter();
"""


def esc(value):
    return escape(str(value))


def panel(title, run):
    terms = esc(" · ".join(run["terms"])) or "无"
    text = f'<div class="panel"><h3>{title} · {esc(run["cited"] or "拒答")}</h3><small>{terms}</small>'
    if not run["hits"]:
        text += "<div>无词项匹配</div>"
    for hit in run["hits"]:
        matched = esc(" · ".join(hit["matched"]))
        text += f"""<div class="hit"><strong>{esc(hit['id'])} / {esc(hit['title'])}</strong>
        <p>{esc(hit['body'])}</p><small>BM25 {hit['score']:.3f} · 覆盖 {hit['coverage']:.1%}
        <br>命中 {matched}</small></div>"""
    return text + "</div>"


def card(case):
    q, a, b = case["query"], case["lexical"], case["bilingual"]
    status = case["change"]
    pair = f' · 配对 {esc(q["pair"])}' if "pair" in q else ""
    scope = " · ".join(esc(q[key]) for key in ("product", "role", "as_of"))
    reasons = dict(product="产品", role="角色", expired="已到期", future="未生效")
    skipped = " / ".join(f"{label} {b['excluded'].get(key, 0)}" for key, label in reasons.items())
    opened = " open" if status == "regressed" else ""
    return f"""<details class="{status} {'pair' if pair else ''}"{opened}>
    <summary><code>{esc(q['id'])}</code><div><strong>{esc(q['text'])}</strong>
    <small>{scope}{pair}</small></div><code class="path">{esc(a['cited'] or '拒答')} → {esc(b['cited'] or '拒答')}</code>
    <mark>{NAMES[status]}</mark></summary>
    <div class="meta">预期 {esc(', '.join(q['gold']) or '拒答')} · 可见 {b['eligible']} 篇
    <small>　排除 {skipped}</small></div>
    <div class="sides">{panel('原词', a)}{panel('双语', b)}</div></details>"""


def render(data):
    a, b = data["summary"]["lexical"], data["summary"]["bilingual"]
    metrics = []
    for key, total, label in [
        ("hits", "answerable", f"检索命中 Hit@{data['k']}"),
        ("good_citations", "answerable", "有依据 · 正确引用"),
        ("false_citations", "unanswerable", "无依据 · 误引 ↓"),
        ("pairs_passed", "pairs", "边界配对 · 双端通过"),
    ]:
        n = b[total]
        value = f"{b[key]} / {n}" if n else "—"
        prev = f"{a[key]} / {n}" if n else "—"
        warn = "warn" if key == "false_citations" and b[key] else ""
        metrics.append(f"""<div class="metric {warn}">{label}<b>{value}</b>
        <div class="track"><i style="width:{100*b[key]/max(n,1):.2f}%"></i></div>
        <small>原词基线　{prev}</small></div>""")
    buttons = "".join(f'<button data-kind="{key}" aria-pressed="{str(key == "all").lower()}">{label}</button>'
                      for key, label in dict(all="全部", **NAMES, pair="配对").items())
    cases = sorted(data["cases"], key=lambda c: list(NAMES).index(c["change"]))
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1"><title>ScopeBench · 检索回归报告</title>
    <style>{STYLE}</style><main><header><strong>ScopeBench</strong><small>检索评测 · 跨角色对照</small></header>
    <h1>双语词表带来了哪些变化？</h1>
    <p>{len(cases)} 条查询　·　{data['documents']} 篇文档　·　{data['concepts']} 组词义　·　引用覆盖门槛 {data['threshold']:.4g}</p>
    <section class="metrics">{''.join(metrics)}</section>
    <p class="hint">双语组越界文档 {b['leaked_ids']} 条，受影响查询 {b['unsafe_rate']:.2%}。拒答要求第一名未达到门槛或没有匹配结果。配对两端都正确且无越界才通过。</p>
    <nav>{buttons}<input type="search" aria-label="搜索报告" placeholder="查问题、配对名或文档 ID"></nav>
    <div class="row"><p>逐题对照　<small id="count" aria-live="polite"></small></p><small>原词 → 双语　·　点击展开证据</small></div>
    {''.join(map(card,cases))}
    <footer>覆盖率按命中的不同查询词数计算。词项相符仍可能缺少答案，请核对原文。</footer></main>
    <script>{SCRIPT}</script></html>"""
