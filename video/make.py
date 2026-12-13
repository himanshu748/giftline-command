"""Generate demo/index.html: Giftline Command demo video (HyperFrames composition)."""
import html, json, pathlib

OUT = pathlib.Path("./demo/index.html")
swap = json.load(open("./demo/assets/swapdesk.json"))
f21 = json.load(open("./demo/assets/fefo21.json"))
f14 = json.load(open("./demo/assets/fefo14.json"))

scenes = []   # (id, start, duration, inner_html)
captions = [] # (start, duration, text)
anim = []     # js lines

def scene(sid, start, dur, inner):
    scenes.append((sid, start, dur, inner))

def cap(start, dur, text):
    captions.append((start, dur, text))

t = 0
# 1 Title
scene("s-title", t, 9, """
<div class="title-wrap">
  <div data-layout-ignore class="eyebrow" id="t-eyebrow">InterSystems Programming Contest · Holiday Rush Supply Chain</div>
  <h1 id="t-h1">Giftline Command</h1>
  <p id="t-sub">Sam's Monday morning on InterSystems Supply Chain Orchestrator</p>
  <div class="chips" id="t-chips"><span>SCO 2026.1</span><span>IRIS + Embedded Python</span><span>IPM package</span><span>Docker</span></div>
</div>""")
anim += [f"tl.from('#t-h1',{{scale:0.96,duration:1.2,ease:'power3.out'}},{t});",
         f"tl.from('#t-chips span',{{opacity:0,y:16,duration:0.4,stagger:0.15}},{t+1.8});"]
t += 9
# 2 The question
scene("s-question", t, 14, """
<div class="q-wrap">
  <div data-layout-ignore class="eyebrow">Friday 11 December 2026 · CrunchCo Distribution</div>
  <h2 id="q-h">Late suppliers have left gift baskets short.<br/>What should Sam fix first?</h2>
  <div class="problems">
    <div class="prob" id="p1"><b>Late suppliers</b><span>candy canes and cookies arrive after the promised date</span></div>
    <div class="prob" id="p2"><b>Expiring stock</b><span>chocolate and cookies age out in the warehouse</span></div>
    <div class="prob" id="p3"><b>Humid air</b><span>winter storms make soft goods go stale</span></div>
  </div>
</div>""")
cap(t+1, 6, "Sam runs the CrunchCo warehouse in the middle of the holiday rush.")
cap(t+7, 7, "Giftline Command turns the SCO data into one answer: what to do first, and why.")
anim += [f"tl.from('#q-h',{{opacity:0,y:30,duration:0.7}},{t+0.3});",
         f"tl.from('.prob',{{opacity:0,y:30,duration:0.5,stagger:0.35}},{t+1.6});"]
t += 14
# 3 Control tower top
scene("s-tower", t, 26, """
<div class="frame big" id="tw-frame"><div class="bar"><i></i><i></i><i></i><span data-layout-ignore>127.0.0.1:8080 · Giftline control tower</span></div>
<div class="shot" data-layout-allow-overflow id="tw-shot"><img src="assets/tower-top.png" id="tw-img"/></div>
<div class="hl" id="tw-hl1" style="left:1094px;top:131px;width:327px;height:111px"></div>
<div class="hl" id="tw-hl2" style="left:199px;top:289px;width:1222px;height:94px"></div>
</div>""")
cap(t+0.5, 7, "One command installs everything on the SCO Community image and loads the official CrunchCo data.")
cap(t+7.5, 9, "The top answer for Monday: cover and move soft goods before the humid window.")
cap(t+16.5, 9.5, "Six numbers frame the day: open revenue, blocked ingredients, stock near expiry, supplier risk, humidity exposure.")
anim += [f"tl.from('#tw-frame',{{opacity:0,scale:0.96,duration:0.8}},{t});",
         f"tl.fromTo('#tw-hl1',{{opacity:0}},{{opacity:1,duration:0.4}},{t+7.5});",
         f"tl.to('#tw-hl1',{{opacity:0,duration:0.4}},{t+16});",
         f"tl.fromTo('#tw-hl2',{{opacity:0}},{{opacity:1,duration:0.4}},{t+16.5});",
         f"tl.to('#tw-hl2',{{opacity:0,duration:0.4}},{t+25});"]
t += 26
# 4 Action queue (tall image pan)
scene("s-actions", t, 28, """
<div class="split">
  <div class="side">
    <div data-layout-ignore class="eyebrow">Monday action queue</div>
    <h3>Ranked by money and risk</h3>
    <ol class="steps" id="aq">
      <li><b>Protect</b> soft goods before the humid window</li>
      <li><b>Swap</b> the basket recipe with the most revenue behind it</li>
      <li><b>Unblock</b> ingredients holding up open orders</li>
      <li><b>Chase</b> missing supplier commitments</li>
      <li><b>Rotate</b> lots first-expired, first-out</li>
      <li><b>Review</b> unreliable suppliers</li>
    </ol>
  </div>
  <div class="tall" data-layout-allow-overflow><img src="assets/actions.png" id="aq-img"/></div>
</div>""")
cap(t+0.5, 9, "Each action carries its evidence: the SCO issue, the lots, the money at stake.")
cap(t+9.5, 9, "Humidity protection comes first, then the Swap Desk recipe change worth the most revenue.")
cap(t+18.5, 9.5, "Then ingredient shortages, missing supplier commitments, FEFO rotation and supplier review.")
anim += [f"tl.from('#aq li',{{opacity:0,x:-30,duration:0.4,stagger:0.4}},{t+0.5});",
         f"tl.fromTo('#aq-img',{{y:0}},{{y:-(1907-940),duration:24,ease:'power1.inOut'}},{t+2});"]
t += 28
# 5 Swap Desk
scene("s-swap", t, 34, f"""
<div class="frame swapf" id="sw-frame" data-layout-allow-overflow><img src="assets/swap.png" id="sw-img"/></div>
<div class="callouts">
  <div class="co" id="co1"><span>Store order lines packable</span><b>812 of 812</b></div>
  <div class="co" id="co2"><span>Forecast baskets short</span><b>4,500 → 3,007</b></div>
  <div class="co hot" id="co3"><span>Forecast revenue protected</span><b>$90,845</b></div>
  <div class="co" id="co4"><span>Fewer units aging out</span><b>8,036</b></div>
</div>""")
cap(t+0.5, 8, "Swap Desk is the twist: when a late supplier leaves a basket short, it repacks the basket.")
cap(t+8.5, 9, "It uses the alternate recipes stored in SC_Data.BOM, and only stock Giftline has to spare.")
cap(t+17.5, 8, "It picks the lots closest to expiring that can still sell 21 days after shipping.")
cap(t+25.5, 8.5, "On the official snapshot: $90,845 of forecast revenue protected and 8,036 fewer units aging out.")
anim += [f"tl.from('#sw-frame',{{opacity:0,y:30,duration:0.7}},{t});",
         f"tl.from('.co',{{opacity:0,x:40,duration:0.5,stagger:0.5}},{t+2});",
         f"tl.to('#sw-img',{{scale:1.04,duration:34,ease:'none'}},{t});"]
t += 34
# 6 Embedded Python terminal
code = html.escape(json.dumps(swap, indent=2))
scene("s-python", t, 20, f"""
<div class="term" id="py-term">
  <div class="bar"><i></i><i></i><i></i><span data-layout-ignore>terminal</span></div>
  <pre><span class="pr">$</span> curl -u $USER:$PASS 'http://127.0.0.1:52773/giftline/swap-desk?asOf=2026-12-11'
<span id="py-out">{code}</span>
<span class="dim">real 0m0.44s</span></pre>
</div>
<div class="tag" id="py-tag">Giftline.SwapDesk.Run() · [ Language = python ] · runs inside IRIS</div>""")
cap(t+0.5, 9.5, "The same planner runs inside IRIS with Embedded Python, reading SC_Data straight from the database.")
cap(t+10, 10, "Same answer as the control tower, in under half a second, served by the Giftline REST API.")
anim += [f"tl.from('#py-term',{{opacity:0,y:30,duration:0.6}},{t});",
         f"tl.from('#py-out',{{opacity:0,duration:0.6}},{t+2});",
         f"tl.from('#py-tag',{{opacity:0,y:20,duration:0.5}},{t+3});"]
t += 20
# 7 Native SCO dashboard
scene("s-dash", t, 26, """
<div class="frame big" id="db-frame"><div class="bar"><i></i><i></i><i></i><span data-layout-ignore>SCO user portal · Giftline/Sam Monday Morning</span></div>
<div class="shot" data-layout-allow-overflow id="db-shot"><img src="assets/dashboard.png" id="db-img"/></div>
<div class="hl" id="db-hl1" style="left:273px;top:83px;width:1328px;height:208px"></div>
<div class="hl" id="db-hl2" style="left:273px;top:297px;width:1330px;height:211px"></div>
<div class="hl" id="db-hl3" style="left:273px;top:511px;width:1330px;height:287px"></div>
</div>""")
cap(t+0.5, 8, "Inside SCO itself, a native dashboard built on the contest cubes and Giftline's KPIs.")
cap(t+8.5, 9, "Swap Desk recipes, supplier on-time by requested and committed date, inventory by expiry status.")
cap(t+17.5, 8.5, "Late store orders, revenue by gift basket, and the humidity forecast from the weather feed.")
anim += [f"tl.from('#db-frame',{{opacity:0,scale:0.96,duration:0.8}},{t});",
         f"tl.fromTo('#db-hl1',{{opacity:0}},{{opacity:1,duration:0.4}},{t+1});",
         f"tl.to('#db-hl1',{{opacity:0,duration:0.4}},{t+8.5});",
         f"tl.fromTo('#db-hl2',{{opacity:0}},{{opacity:1,duration:0.4}},{t+8.5});",
         f"tl.to('#db-hl2',{{opacity:0,duration:0.4}},{t+17.5});",
         f"tl.fromTo('#db-hl3',{{opacity:0}},{{opacity:1,duration:0.4}},{t+17.5});",
         f"tl.to('#db-hl3',{{opacity:0,duration:0.4}},{t+25.5});"]
t += 26
# 8 Humidity
scene("s-humid", t, 26, """
<div class="split">
  <div class="hucol">
    <div class="frame prod" id="hu-frame"><img src="assets/production-crop.png" id="hu-img"/></div>
    <div class="issue" id="hu-issue">
      <div class="ih"><span class="pill">WarehouseHumidity</span><span class="st">open · severity 2</span></div>
      <b>High outdoor humidity forecast for LOC-WARE-001: 29 damp hours ahead, peak 92%</b>
      <div class="im">GL-HUM-LOC-WARE-001-20261210T0100Z · triggered by KPI GiftlineDampHoursAhead · impacts Location LOC-WARE-001</div>
    </div>
  </div>
  <div class="side">
    <div data-layout-ignore class="eyebrow">Data Integration · Business KPI · Issue Management</div>
    <h3>Humidity alerts inside SCO's production</h3>
    <ol class="steps" id="hu-steps">
      <li><b>Giftline Humidity Feed</b> polls the NWS hourly forecast</li>
      <li><b>Giftline Humidity Ingest</b> stores each hour and rebuilds the humidity cube</li>
      <li><b>GiftlineDampHoursAhead</b> KPI: 29 damp hours, warning at 2</li>
      <li><b>WarehouseHumidity</b> issue opens, refreshes and closes on its own</li>
    </ol>
  </div>
</div>""")
cap(t+0.5, 9, "The humidity feed runs in SCO's own interoperability production and polls the weather every hour.")
cap(t+9.5, 8, "Runs of two or more hours at 80% humidity feed the GiftlineDampHoursAhead Business KPI.")
cap(t+17.5, 8.5, "When the KPI hits its warning threshold, SCO Issue Management gets a WarehouseHumidity issue.")
anim += [f"tl.from('#hu-frame',{{opacity:0,x:-40,duration:0.7}},{t});",
         f"tl.from('#hu-steps li',{{opacity:0,x:30,duration:0.4,stagger:1.2}},{t+1});",
         f"tl.from('#hu-issue',{{opacity:0,y:30,duration:0.6}},{t+17.5});"]
t += 26
# 9 FEFO + suppliers
fe = html.escape
scene("s-fefo", t, 22, f"""
<div class="split even">
  <div class="term small" id="fe-term">
    <div class="bar"><i></i><i></i><i></i><span data-layout-ignore>FEFO next-lot API</span></div>
    <pre><span class="pr">$</span> GET /giftline/next-lot?sku=PART004&amp;location=LOC-WARE-001&amp;asOf=2026-12-11
<span class="ok">→ lot expiring {fe(f21['expiresAt'])}, {f21['quantity']} units (21-day rule)</span>

<span class="pr">$</span> GET /giftline/next-lot?sku=PART004&amp;...&amp;minDays=14
<span class="ok">→ lot expiring {fe(f14['expiresAt'])}, {f14['quantity']} units</span>

<span class="dim">Expired lots and lots inside the no-ship window are skipped.</span></pre>
  </div>
  <div class="frame sup" id="fe-sup"><img src="assets/suppliers.png"/></div>
</div>""")
cap(t+0.5, 10.5, "The FEFO lot API skips expired stock and anything expiring within three weeks. The window is a parameter.")
cap(t+11, 11, "Supplier on-time KPIs come from a DeepSee cube, split by requested and committed delivery dates.")
anim += [f"tl.from('#fe-term',{{opacity:0,y:30,duration:0.6}},{t});",
         f"tl.from('#fe-sup',{{opacity:0,y:30,duration:0.6}},{t+10.5});"]
t += 22
# 10 Close
scene("s-close", t, 16, """
<div class="title-wrap">
  <div data-layout-ignore class="eyebrow">Built on the official contest data</div>
  <h2 id="c-h">python3 install.py</h2>
  <div class="bonus" id="c-b">
    <span>All 4 contest tasks</span><span>Swap Desk</span><span>Embedded Python</span><span>IPM module</span><span>Own dataset</span><span>Docker</span>
  </div>
  <p id="c-url">github.com/himanshu748/giftline-command</p>
</div>""")
cap(t+0.5, 7.5, "One command from a clean clone. Every number in this video comes from the official contest data.")
cap(t+8, 8, "Giftline Command: what Sam should do first on a December Monday.")
anim += [f"tl.from('#c-h',{{opacity:0,y:30,duration:0.7}},{t+0.3});",
         f"tl.from('#c-b span',{{opacity:0,y:16,duration:0.4,stagger:0.2}},{t+1.2});",
         f"tl.from('#c-url',{{opacity:0,duration:0.6}},{t+3});"]
t += 16
TOTAL = t

# scene fades
for sid, start, dur, _ in scenes:
    if start == 0:
        anim.append(f"tl.set('#{sid}',{{opacity:1}},0);")
    else:
        anim.append(f"tl.fromTo('#{sid}',{{opacity:0}},{{opacity:1,duration:0.5}},{start});")
    anim.append(f"tl.to('#{sid}',{{opacity:0,duration:0.5}},{start+dur-0.5});")
for i, (start, dur, _) in enumerate(captions):
    anim.append(f"tl.fromTo('#cap{i}',{{opacity:0,y:12}},{{opacity:1,y:0,duration:0.35}},{start});")
    anim.append(f"tl.to('#cap{i}',{{opacity:0,duration:0.3}},{start+dur-0.3});")
anim.append(f"tl.fromTo('#progress',{{scaleX:0}},{{scaleX:1,duration:{TOTAL},ease:'none'}},0);")

css = (pathlib.Path("./build/style.css").read_text())
scene_html = "\n".join(f'<section id="{sid}" class="clip scene" data-start="{s}" data-duration="{d}" data-track-index="0">{inner}</section>' for sid, s, d, inner in scenes)
cap_html = "\n".join(f'<div id="cap{i}" class="clip caption" data-start="{s}" data-duration="{d}" data-track-index="1">{html.escape(txt)}</div>' for i, (s, d, txt) in enumerate(captions))
doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=1920, height=1080" />
<script src="assets/gsap.min.js"></script>
<style>{css}</style>
</head>
<body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{TOTAL}" data-width="1920" data-height="1080">
<div class="bg"></div>
{scene_html}
{cap_html}
<div id="progress"></div>
</div>
<script>
const tl = gsap.timeline({{ paused: true }});
{chr(10).join(anim)}
window.__timelines = window.__timelines || {{}};
window.__timelines["main"] = tl;
tl.seek(0);
</script>
</body>
</html>
"""
OUT.write_text(doc)
print("total seconds", TOTAL, "captions", len(captions))
