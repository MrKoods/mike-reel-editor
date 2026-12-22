"""Write the HyperFrames composition (index.html) and the sound-effect cue list for one reel.

Graphics come from a plan (plan.json, written by Claude from prompts/graphics-plan.md). Times in a plan
are anchors on the transcript, so the same plan survives a re-cut:
    {"word": "quit", "nth": 1, "offset": -0.05}   # start of the 1st word beginning with "quit", minus 0.05 s
    {"t": 1.9}                                     # a fixed time in the finished reel
"""
import html
import json

GOLD, RED, GREEN, NAVY = "#F2C14E", "#E5484D", "#2FB36E", "#0A1A2B"
ICONS = {
    "x": f'<svg viewBox="0 0 24 24" width="46" height="46"><circle cx="12" cy="12" r="11" fill="{RED}"/><path d="M8 8l8 8M16 8l-8 8" stroke="#fff" stroke-width="2.8" stroke-linecap="round"/></svg>',
    "check": f'<svg viewBox="0 0 24 24" width="46" height="46"><circle cx="12" cy="12" r="11" fill="{GREEN}"/><path d="M7 12.5l3.2 3.2L17 9" stroke="#fff" stroke-width="2.8" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    "house": f'<svg viewBox="0 0 24 24" width="46" height="46"><path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z" fill="{NAVY}"/></svg>',
    "cash": f'<svg viewBox="0 0 24 24" width="46" height="46"><rect x="2" y="6" width="20" height="12" rx="2" fill="{NAVY}"/><circle cx="12" cy="12" r="3.2" fill="{GOLD}"/></svg>',
    "chain": f'<svg viewBox="0 0 24 24" width="46" height="46"><path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1" stroke="{NAVY}" stroke-width="2.6" fill="none" stroke-linecap="round"/></svg>',
    "": "",
}
STYLES = {"", "strike", "gold", "dark", "shrink"}


def _norm(s):
    return s.lower().strip(".,?!:;\"'")


def resolve(anchor, words):
    if isinstance(anchor, (int, float)):
        return float(anchor)
    if "t" in anchor:
        return float(anchor["t"]) + float(anchor.get("offset", 0))
    want, nth, k = anchor["word"].lower(), int(anchor.get("nth", 1)), 0
    for w in words:
        if _norm(w["text"]).startswith(want):
            k += 1
            if k == nth:
                return round(w["start"] + float(anchor.get("offset", 0)), 3)
    raise KeyError(f'plan anchor "{anchor["word"]}" #{nth} is not in the transcript')


def caption_groups(words, max_words=3, max_chars=15, gap=0.2):
    groups, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        if (len(cur) >= max_words or len(" ".join(x["text"] for x in cur)) >= max_chars or w["text"][-1:] in ".,?:!"
                or nxt is None or nxt["start"] - w["end"] >= gap):
            groups.append(cur)
            cur = []
    return groups


def build(words, duration, layout, style, plan=None, video_src="clip.mp4"):
    """Returns (index_html, sfx_cues, warnings)."""
    D = round(duration, 3)
    top, cap_top, hook_top = layout["graphics_top"], layout["caption_top"], layout["hook_top"]
    karaoke = style.get("captions") == "karaoke"
    warnings, js, sfx, divs = [], [], [], []
    plan = plan or {}
    if style.get("sfx"):
        sfx.append({"t": 0.0, "f": "05-whoosh-fast.mp3", "db": -18})

    hook = plan.get("hook") if style.get("hook") else None
    hook_until = 0
    if hook:
        hook_until = resolve(hook.get("until", {"t": 4.3}), words)
        divs.append(f'<div id="hook" class="clip" data-start="0" data-duration="{hook_until:.3f}" data-track-index="3">'
                    f'<div class="k">{html.escape(hook["text"].upper())}</div></div>')
        js += ['tl.from("#hook .k", {y:-14, duration:.3, ease:"power3.out"}, 0.02);',
               f'tl.to("#hook", {{opacity:0, duration:.2}}, {hook_until - 0.25:.3f});']

    if style.get("popups"):
        for gi, p in enumerate(plan.get("pops", [])):
            gid = f"p{gi + 1}"
            try:
                gs, ge = resolve(p["start"], words), resolve(p["end"], words)
            except KeyError as e:
                warnings.append(f"pop-up {gid} skipped: {e}")
                continue
            if ge <= gs:
                warnings.append(f"pop-up {gid} skipped: ends before it starts")
                continue
            inner, cids = [], []
            for ci, c in enumerate(p["chips"]):
                cid = f"{gid}{chr(97 + ci)}"
                cids.append(cid)
                st = c.get("style", "")
                if st not in STYLES:
                    warnings.append(f"{cid}: unknown style {st!r}, drawn plain")
                    st = ""
                ct = resolve(c.get("at", p["start"]), words)
                occl = " data-layout-allow-occlusion" if st == "strike" else ""
                inner.append(f'<div class="chip {st}" id="{cid}"{occl}>{ICONS.get(c.get("icon", ""), "")}'
                             f'<span{occl}>{html.escape(c["text"].upper())}</span>'
                             + ('<i class="strk"></i>' if st == "strike" else "") + "</div>")
                js.append(f'tl.fromTo("#{cid}",{{opacity:0,scale:.6,y:18}},{{opacity:1,scale:1,y:0,duration:.26,ease:"back.out(1.8)"}},{ct:.3f});')
                if style.get("sfx"):
                    sfx.append({"t": round(ct, 3), "f": "11-pop-sticker.mp3", "db": -22})
                if st == "strike":
                    js.append(f'tl.fromTo("#{cid} .strk",{{scaleX:0}},{{scaleX:1,duration:.22,ease:"power2.out"}},{ct + 0.35:.3f});')
                if st == "shrink":
                    js.append(f'tl.to("#{cid}",{{scale:.86,duration:1.0,ease:"power2.inOut"}},{ct + 0.45:.3f});')
            if "dim" in p:
                dt = resolve(p["dim"]["at"], words)
                targets = ",".join(f'"#{cids[i]}"' for i in p["dim"]["chips"] if i < len(cids))
                js.append(f'tl.to([{targets}],{{opacity:.45,duration:.2}},{dt:.3f});')
            row = " row" if p.get("layout") == "row" else ""
            divs.append(f'<div class="pop clip{row}" id="{gid}" data-start="{gs:.3f}" data-duration="{ge - gs:.3f}" data-track-index="2">{"".join(inner)}</div>')
            js.append(f'tl.to("#{gid}",{{opacity:0,scale:.94,duration:.2,ease:"power2.in"}},{ge - 0.22:.3f});')
        if style.get("sfx"):
            for h in plan.get("hits", []):
                try:
                    sfx.append({"t": round(resolve(h, words), 3), "f": "01-cinematic-hit-a.mp3", "db": -23})
                except KeyError as e:
                    warnings.append(f"hit skipped: {e}")

    caps = []
    groups = caption_groups(words)
    for gi, g in enumerate(groups):
        gid = f"g{gi}"
        spans = " ".join(f'<span class="w" id="{gid}w{wi}">{html.escape(w["text"].upper())}</span>' for wi, w in enumerate(g))
        caps.append(f'<div class="cg" id="{gid}">{spans}</div>')
        gs, ge = g[0]["start"] - 0.05, g[-1]["end"] + 0.15
        if gi + 1 < len(groups):   # groups never overlap
            ge = min(ge, groups[gi + 1][0]["start"] - 0.06)
        js.append(f'tl.fromTo("#{gid}",{{opacity:0,y:16,scale:.94}},{{opacity:1,y:0,scale:1,duration:.1,ease:"back.out(2)"}},{gs:.3f});')
        if karaoke:
            for wi, w in enumerate(g):
                js.append(f'tl.to("#{gid}w{wi}",{{color:"{GOLD}",duration:.05}},{w["start"]:.3f});')
                js.append(f'tl.to("#{gid}w{wi}",{{color:"#ffffff",duration:.07}},{w["end"]:.3f});')
        js.append(f'tl.to("#{gid}",{{opacity:0,duration:.05}},{ge - 0.05:.3f});')
        js.append(f'tl.set("#{gid}",{{visibility:"hidden"}},{ge:.3f});')

    bar = (f'<div id="bar" class="clip" data-start="0" data-duration="{D}" data-track-index="4"></div>'
           if style.get("progress_bar") else "")
    if bar:
        js.insert(0, f'tl.fromTo("#bar", {{scaleX:0}}, {{scaleX:1, duration:{D}, ease:"none"}}, 0);')
    shade = style.get("shade", True)

    doc = f"""<!doctype html>
<html lang="en" data-resolution="portrait">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=1080, height=1920" />
<script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
<style>
* {{ margin:0; padding:0; box-sizing:border-box; }}
html, body {{ width:1080px; height:1920px; overflow:hidden; background:#000; }}
#root {{ width:100%; height:100%; position:relative; font-family:Montserrat, sans-serif; color:#fff; overflow:hidden; }}
#v {{ position:absolute; inset:0; width:1080px; height:1920px; object-fit:cover; }}
#shade {{ position:absolute; inset:0; background:linear-gradient(180deg, rgba(0,0,0,.35) 0%, rgba(0,0,0,0) 16%, rgba(0,0,0,0) 46%, rgba(0,0,0,.6) 66%, rgba(0,0,0,.35) 100%); }}
#bar {{ position:absolute; left:0; top:0; height:10px; width:1080px; background:{GOLD}; transform-origin:0 50%; }}
#hook {{ position:absolute; left:120px; right:192px; top:{hook_top}px; text-align:center; }}
#hook .k {{ display:inline-block; font:800 30px Montserrat; letter-spacing:.2em; color:{NAVY}; background:{GOLD}; padding:12px 24px; border-radius:12px; box-shadow:0 8px 24px rgba(0,0,0,.35); }}
.pop {{ position:absolute; left:120px; right:192px; top:{top}px; display:flex; flex-direction:column; align-items:center; gap:14px; }}
.chip {{ position:relative; display:flex; align-items:center; gap:14px; background:#fff; color:{NAVY}; font:900 46px Montserrat; padding:12px 28px 12px 20px; border-radius:22px; box-shadow:0 12px 30px rgba(0,0,0,.4); white-space:nowrap; }}
.chip.gold {{ background:{GOLD}; padding-left:30px; }}
.pop.row {{ flex-direction:row; flex-wrap:wrap; justify-content:center; gap:12px 10px; }}
.pop.row .chip:last-child {{ margin-top:2px; }}
.chip.dark {{ background:rgba(10,26,43,.92); color:#fff; padding:8px 20px; font-size:33px; }}
.chip.shrink {{ background:{GOLD}; padding-left:30px; font-size:46px; }}
.chip .strk {{ position:absolute; left:84px; right:24px; top:50%; height:7px; margin-top:-3px; background:{RED}; border-radius:4px; transform-origin:0 50%; }}
.cg {{ position:absolute; left:120px; right:192px; top:{cap_top}px; text-align:center; white-space:nowrap; font:900 54px/1.1 Montserrat; opacity:0; text-shadow:0 0 6px #000, 0 4px 16px rgba(0,0,0,.85); }}
.cg .w {{ display:inline-block; }}
</style>
</head>
<body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{D}" data-width="1080" data-height="1920">
  <video id="v" class="clip" src="{video_src}" data-start="0" data-duration="{D}" data-track-index="0" data-has-audio="true"></video>
  {f'<div id="shade" class="clip" data-start="0" data-duration="{D}" data-track-index="1"></div>' if shade else ""}
  {bar}
  {"".join(divs)}
  <div id="caps" class="clip" data-start="0" data-duration="{D}" data-track-index="5" data-track-kind="captions" style="position:absolute;inset:0">{"".join(caps)}</div>
</div>
<script>
const tl = gsap.timeline({{ paused: true }});
{chr(10).join(js)}
window.__timelines = window.__timelines || {{}};
window.__timelines["main"] = tl;
tl.seek(0);
</script>
</body>
</html>
"""
    return doc, sorted(sfx, key=lambda s: s["t"]), warnings


def write_project(dirpath, doc):
    (dirpath / "index.html").write_text(doc, encoding="utf-8")
    (dirpath / "hyperframes.json").write_text(json.dumps({
        "$schema": "https://hyperframes.heygen.com/schema/hyperframes.json",
        "registry": "https://raw.githubusercontent.com/heygen-com/hyperframes/main/registry",
        "paths": {"blocks": "compositions", "components": "compositions/components", "assets": "assets"},
        "media": {"autoProxy": True}}, indent=2))
