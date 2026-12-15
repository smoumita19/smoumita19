#!/usr/bin/env python3
"""Build the animated hero for the profile README.

Two hero styles share one layout, so the README never changes:
  tree    a circuit trace that grows from the name and branches into the projects
  neural  a neural network: skills fire through two hidden layers into the projects

Writes, for each mode (dark, light):
  assets/tree-<mode>-top.svg        name and the drawing above the cards
  assets/tree-<mode>-<n>.svg        one card per project (n = 1..6), each linked in the README
  assets/tree-<mode>-footer.svg     live status line
  assets/stack-<mode>.svg           skills card
  assets/ask-<mode>.svg             "ask my AI" button

All pieces are crops of one drawing, so they line up and share one animation timeline.
Live data (stars, latest push) comes from the GitHub API; run with --offline to skip it.

Usage: python scripts/build_tree.py [--style tree|neural] [--palette aurora|champagne|glacier] [--offline]
Standard library only, so the GitHub Action needs no installs.
"""
import html
import json
import os
import random
import sys
import urllib.request
from datetime import datetime, timezone

USER = "smoumita19"
NAME = "Moumita Sen"
ROLE = "SOFTWARE ENGINEER  ·  APPLIED AI & BACKEND  ·  BENGALURU"
STYLE = "neural"
PALETTE = "aurora"

BRANCHES = [("AI · LLM APPS", 150), ("DEV TOOLS · TS / JS", 450), ("SYSTEMS · JAVA / WEB", 750)]
PROJECTS = [  # repo, tagline, language, branch index, side
    ("mockio", "AI interview coach", "typescript", 0, -1),
    ("chat-with-pdf", "hybrid RAG for PDFs", "python", 0, 1),
    ("chroma", "recolor any website", "typescript", 1, -1),
    ("snapshot", "save pages offline", "javascript", 1, 1),
    ("distributed-job-engine", "lease-based scheduler", "java", 2, -1),
    ("allplat", "client company site", "typescript", 2, 1),
]
LIGHT_ORDER = [0, 2, 4, 1, 3, 5]  # cards light up alternating across the row
INPUTS = ["llms", "rag", "python", "ts / js", "java", "spring boot"]  # neural input layer
FEEDS = {  # which input skills each project is built with
    "mockio": ["llms", "ts / js"],
    "chat-with-pdf": ["rag", "python"],
    "chroma": ["ts / js"],
    "snapshot": ["ts / js"],
    "distributed-job-engine": ["java", "spring boot"],
    "allplat": ["ts / js"],
}

SKILLS = [
    ("ai & llms", ["Azure OpenAI", "OpenAI API", "RAG", "Agents", "Azure AI Search", "Claude Code"]),
    ("languages", ["Java", "Python", "SQL", "TypeScript", "JavaScript", "C#"]),
    ("frameworks", ["Spring Boot", "FastAPI", "Hibernate", ".NET", "Node.js", "Angular", "React"]),
    ("cloud & data", ["Azure", "Docker", "GitHub Actions", "PostgreSQL", "SQL Server", "Cosmos DB"]),
    ("auth & testing", ["Entra ID SSO", "RBAC", "OAuth 2.0", "JWT", "Playwright", "JUnit", "Quartz"]),
]

# Two accents per palette and mode; everything else is mixed from them and the page colour.
# Backgrounds match GitHub's own page colours so the sliced pieces join without seams.
PALETTES = {
    "aurora": {"dark": ("#a78bfa", "#ff4fd8"), "light": ("#6d28d9", "#db2777")},
    "champagne": {"dark": ("#d4b483", "#f3e2bf"), "light": ("#946c2c", "#b8893f")},
    "glacier": {"dark": ("#60a5fa", "#e0f2fe"), "light": ("#1d4ed8", "#0ea5e9")},
}

W, H = 900, 640
CYCLE, STEP, TRAVEL = 9.0, 1.5, 0.13
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"
CROPS = {"top": (0, 0, 900, 410), "footer": (0, 535, 900, 105)}
for i in range(6):
    CROPS[str(i + 1)] = (150 * i, 410, 150, 125)


def esc(s):
    return html.escape(str(s))


def mix(c1, c2, t):
    """Blend hex colour c1 into c2 by t (0 = c2, 1 = c1)."""
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x * t + y * (1 - t)):02x}" for x, y in zip(a, b))


def theme(palette, mode):
    acc, acc2 = PALETTES[palette][mode]
    dark = mode == "dark"
    bg = "#0d1117" if dark else "#ffffff"
    return dict(
        mode=mode, bg=bg, acc=acc, acc2=acc2, lit=acc, spark=acc2,
        dots=mix(acc, bg, .10 if dark else .16), deco=mix(acc, bg, .16 if dark else .28),
        trace=mix(acc, bg, .30 if dark else .45), edge=mix(acc, bg, .14 if dark else .16),
        pill=mix(acc, bg, .07 if dark else .06), pills=mix(acc, bg, .38 if dark else .45), pillt=mix(acc2, acc, .5) if dark else acc,
        card=mix(acc, bg, .05 if dark else .035), cards=mix(acc, bg, .30 if dark else .40),
        cardhi=acc2, cardmid=mix(acc, bg, .55 if dark else .7),
        name="#f5f6f8" if dark else "#1f2328", sub="#8b949e" if dark else "#59636e",
        pn="#e6edf3" if dark else "#1f2328", pl="#8b949e" if dark else "#59636e", lang=acc,
        halo=".30" if dark else ".28", glow=dark)


def fade(t, d=1.2):
    return f'<animate attributeName="opacity" from="0" to="1" begin="{t:.2f}s" dur="{d}s" fill="freeze"/>'


def draw(t, d=2.4):
    return (f'<animate attributeName="stroke-dashoffset" from="1" to="0" begin="{t:.2f}s" dur="{d}s" '
            f'calcMode="spline" keyTimes="0;1" keySplines=".6 0 .2 1" fill="freeze"/>')


def pulse(attr, values, begin, at=TRAVEL):
    a, b, c = at, at + .03, at + .3
    return (f'<animate attributeName="{attr}" values="{values}" keyTimes="0;{a:.3f};{b:.3f};{c:.3f};1" '
            f'dur="{CYCLE}s" begin="{begin:.2f}s" repeatCount="indefinite"/>')


def spark(d, begin, t, glow, travel=TRAVEL, r=3.2):
    return (f'<circle r="{r}" fill="{t["spark"]}" opacity="0"{glow}>'
            f'<animateMotion path="{d}" dur="{CYCLE}s" begin="{begin:.2f}s" repeatCount="indefinite" keyPoints="0;1;1" keyTimes="0;{travel:.3f};1" calcMode="linear"/>'
            f'<animate attributeName="opacity" values="0;1;1;0;0" keyTimes="0;.01;{travel:.3f};{travel + .01:.3f};1" dur="{CYCLE}s" begin="{begin:.2f}s" repeatCount="indefinite"/></circle>')


def ago(iso):
    if not iso:
        return ""
    d = (datetime.now(timezone.utc) - datetime.fromisoformat(iso.replace("Z", "+00:00"))).days
    if d < 1:
        return "today"
    if d < 2:
        return "yesterday"
    if d < 60:
        return f"{d} days ago"
    if d < 730:
        return f"{d // 30} months ago"
    return f"{d // 365} years ago"


def fetch_live():
    """Stars per project, plus the most recently pushed public repo."""
    tok = os.environ.get("GITHUB_TOKEN")
    req = urllib.request.Request(f"https://api.github.com/users/{USER}/repos?per_page=100&sort=pushed",
                                 headers={"Accept": "application/vnd.github+json",
                                          **({"Authorization": f"Bearer {tok}"} if tok else {})})
    with urllib.request.urlopen(req, timeout=20) as r:
        repos = json.load(r)
    own = [r for r in repos if not r["fork"] and r["name"] != USER]
    latest = max(own, key=lambda r: r["pushed_at"]) if own else None
    return dict(stars={r["name"]: r["stargazers_count"] for r in repos},
                count=len(own),
                latest=(latest["name"], latest["pushed_at"]) if latest else None)


# ---------- shared pieces ----------

def defs(t):
    return (f'<defs><pattern id="dots" width="24" height="24" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r="1" fill="{t["dots"]}"/></pattern>'
            f'<linearGradient id="lg" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="900" y2="0"><stop offset="0" stop-color="{t["acc"]}"/><stop offset="1" stop-color="{t["acc2"]}"/></linearGradient>'
            f'<filter id="glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="{3.2 if t["glow"] else 2}" result="b"/>'
            '<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
            '<filter id="soft" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="7"/></filter></defs>'
            f'<rect width="{W}" height="{H}" fill="{t["bg"]}"/><rect width="{W}" height="{H}" fill="url(#dots)"/>')


def decode_name(t, y=78, start=.2):
    """The name resolves out of scrambled glyphs, one letter after another."""
    rnd = random.Random(19)
    glyphs = "01<>/{}#$%&*+=?ABCDEFGHJKLMNPQRSTUVWXYZ"
    adv = 26  # monospace advance at 40px plus letter spacing
    x0 = 450 - adv * (len(NAME) - 1) / 2
    o = [f'<g font-family="{MONO}" font-size="40" font-weight="600" text-anchor="middle">']
    for i, ch in enumerate(NAME):
        if ch == " ":
            continue
        x = x0 + adv * i
        t0 = start + .07 * i
        for j in range(5):
            b = t0 + j * .07
            o.append(f'<text x="{x:.1f}" y="{y}" fill="{t["acc2"] if t["glow"] else t["acc"]}" opacity="0">{esc(rnd.choice(glyphs))}'
                     f'<set attributeName="opacity" to=".8" begin="{b:.2f}s" dur=".07s"/></text>')
        o.append(f'<text x="{x:.1f}" y="{y}" fill="{t["name"]}" opacity="0">{esc(ch)}'
                 f'<set attributeName="opacity" to="1" begin="{t0 + .35:.2f}s" fill="freeze"/></text>')
    o.append('</g>')
    o.append(f'<g opacity="0">{fade(start + .07 * len(NAME) + .3, .8)}<text x="450" y="108" text-anchor="middle" font-family="{MONO}" font-size="13" '
             f'letter-spacing="3" fill="{t["sub"]}">{esc(ROLE)}</text></g>')
    return "\n".join(o)


def name_lines(repo, lx, y0, t):
    """Repo name in a card; a long one breaks at the hyphen nearest its middle."""
    style = f'text-anchor="middle" font-family="{MONO}" font-size="13" font-weight="600" fill="{t["pn"]}"'
    if len(repo) <= 16:
        return f'<text x="{lx}" y="{y0 + 31}" {style}>{esc(repo)}</text>'
    cut = min((i for i, c in enumerate(repo) if c == "-"), key=lambda i: abs(i - len(repo) / 2))
    style = style.replace('font-size="13"', 'font-size="12"')
    return (f'<text x="{lx}" y="{y0 + 24}" {style}>{esc(repo[:cut + 1])}</text>'
            f'<text x="{lx}" y="{y0 + 38}" {style}>{esc(repo[cut + 1:])}</text>')


def cards(t, live, begins, glow, at=TRAVEL):
    o = []
    for i, p in enumerate(PROJECTS):
        repo, tag, lang = p[0], p[1], p[2]
        lx = 75 + 150 * i
        x0, y0, cw, ch = lx - 68, 440, 136, 78
        stars = live["stars"].get(repo, 0)
        b = begins[i]
        o.append(f'<g opacity="0">{fade(2.2 + .1 * i)}'
                 f'<rect x="{x0}" y="{y0}" width="{cw}" height="{ch}" rx="10" fill="url(#lg)" opacity="0" filter="url(#soft)">'
                 f'{pulse("opacity", "0;0;%s;.05;0" % t["halo"], b, at)}</rect>'
                 f'<rect x="{x0}" y="{y0}" width="{cw}" height="{ch}" rx="10" fill="{t["card"]}" stroke="{t["cards"]}">'
                 f'{pulse("stroke", ";".join(t[k] for k in ("cards", "cards", "cardhi", "cardmid", "cards")), b, at)}</rect>'
                 f'<circle cx="{lx}" cy="{y0}" r="3.5" fill="{t["bg"]}" stroke="{t["lit"]}"/>'
                 f'{name_lines(repo, lx, y0, t)}'
                 f'<text x="{lx}" y="{y0 + (56 if len(repo) > 16 else 50)}" text-anchor="middle" font-family="{MONO}" font-size="10.5" fill="{t["pl"]}">{esc(tag)}</text>'
                 f'<text x="{lx}" y="{y0 + (70 if len(repo) > 16 else 66)}" text-anchor="middle" font-family="{MONO}" font-size="10.5" fill="{t["lang"]}">'
                 f'{esc(lang + (f"  ★ {stars}" if stars else ""))}</text></g>')
    return o


def footer(t, live, idle):
    if live.get("latest"):
        repo, when = live["latest"]
        status = f"latest push: {repo}, {ago(when)}"
        if live.get("count"):
            status = f"{live['count']} public repos  ·  " + status
    else:
        status = idle
    deco = ["M0 600 H40 L70 570 H130", "M900 600 H860 L830 570 H770"]
    o = [f'<path d="{d}" pathLength="1" stroke-dasharray="1" stroke-dashoffset="1" fill="none" stroke="{t["deco"]}" stroke-width="1.6">{draw(1 + .2 * i)}</path>'
         for i, d in enumerate(deco)]
    o.append(f'<g opacity="0">{fade(2.8)}<text x="450" y="590" text-anchor="middle" font-family="{MONO}" font-size="13" fill="{t["pl"]}">'
             f'<tspan fill="{t["lit"]}">❯</tspan> {esc(status)}<tspan fill="{t["lit"]}"> ▍'
             f'<animate attributeName="opacity" values="1;0" dur="1.1s" calcMode="discrete" repeatCount="indefinite"/></tspan></text></g>')
    return o


# ---------- hero styles ----------

def tree(t, live):
    glow = ' filter="url(#glow)"'
    o = [defs(t)]
    a = o.append
    for i, d in enumerate(["M0 120 H60 L90 150 H160", "M900 120 H840 L810 150 H740", "M30 0 V40 L60 70 V96", "M870 0 V40 L840 70 V96"]):
        a(f'<path d="{d}" pathLength="1" stroke-dasharray="1" stroke-dashoffset="1" fill="none" stroke="{t["deco"]}" stroke-width="1.6">{draw(.3 + .15 * i)}</path>')
    a(decode_name(t))
    paths = []
    for i, p in enumerate(PROJECTS):
        x = BRANCHES[p[3]][1]
        d = f"M450 150 V205 H{x} V320 L{x + 75 * p[4]} 395 V440"
        paths.append(d)
        a(f'<path d="{d}" pathLength="1" stroke-dasharray="1" stroke-dashoffset="1" fill="none" stroke="{t["trace"]}" '
          f'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">{draw(.9 + .12 * i)}</path>')
    a(f'<g opacity="0">{fade(.6)}<circle cx="450" cy="150" r="9" fill="none" stroke="{t["lit"]}" opacity=".35"/>'
      f'<circle cx="450" cy="150" r="4" fill="url(#lg)"{glow}><animate attributeName="opacity" values="1;.45;1" dur="4s" repeatCount="indefinite"/></circle></g>')
    pills = []  # drawn last so the glowing traces pass behind them
    for k, (name, x) in enumerate(BRANCHES):
        w = len(name) * 8.2 + 28
        for cy in (205, 320):
            a(f'<circle cx="{x}" cy="{cy}" r="3" fill="{t["bg"]}" stroke="{t["cardmid"]}" opacity="0">{fade(1.4)}</circle>')
        pills.append(f'<g opacity="0">{fade(1.6 + .15 * k)}'
                     f'<rect x="{x - w / 2:.1f}" y="250" width="{w:.1f}" height="26" rx="13" fill="{t["pill"]}" stroke="{t["pills"]}"/>'
                     f'<text x="{x}" y="267" text-anchor="middle" font-family="{MONO}" font-size="11" font-weight="500" letter-spacing="2" fill="{t["pillt"]}">{esc(name)}</text></g>')
    begins = [3.0 + LIGHT_ORDER.index(i) * STEP for i in range(6)]
    o.extend(cards(t, live, begins, glow))
    for i, d in enumerate(paths):
        a(f'<path d="{d}" fill="none" stroke="url(#lg)" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" opacity="0"{glow}>'
          f'<animate attributeName="opacity" values="0;.8;.8;0;0" keyTimes="0;.02;{TRAVEL:.3f};{TRAVEL + .08:.3f};1" dur="{CYCLE}s" begin="{begins[i]}s" repeatCount="indefinite"/></path>')
        a(spark(d, begins[i], t, glow))
    o.extend(pills)
    o.extend(footer(t, live, f"current flowing through {len(PROJECTS)} repos"))
    return "\n".join(o)


def curve(p, q):
    (x1, y1), (x2, y2) = p, q
    m = (y1 + y2) / 2
    return f"C{x1} {m:.0f} {x2} {m:.0f} {x2} {y2}"


def neural(t, live):
    """Skills (input layer) fire through two hidden layers into the projects built with them."""
    glow = ' filter="url(#glow)"'
    rnd = random.Random(11)
    L = [
        [(125 + 130 * i, 185) for i in range(6)],
        [(110 + 97 * i, 265) for i in range(8)],
        [(135 + 105 * i, 345) for i in range(7)],
        [(75 + 150 * i, 440) for i in range(6)],  # the card tops
    ]
    REACH = 165

    def linked(p, q):
        return abs(p[0] - q[0]) <= REACH

    o = [defs(t)]
    a = o.append
    a(decode_name(t))
    # sparse, curved synapses: each neuron reaches only its neighbours in the next layer
    k = 0
    for li in range(3):
        for p in L[li]:
            for q in L[li + 1]:
                if linked(p, q):
                    a(f'<path d="M{p[0]} {p[1]} {curve(p, q)}" fill="none" pathLength="1" stroke-dasharray="1" stroke-dashoffset="1" '
                      f'stroke="{t["edge"]}" stroke-width=".9">{draw(1.0 + li * .45 + (k % 11) * .03, 1.2)}</path>')
                    k += 1
    # input skills as pills
    for i, (x, y) in enumerate(L[0]):
        lab = INPUTS[i]
        w = len(lab) * 7 + 22
        a(f'<g opacity="0">{fade(.9 + .08 * i, .8)}<rect x="{x - w / 2:.1f}" y="{y - 37}" width="{w:.1f}" height="20" rx="10" fill="{t["pill"]}" stroke="{t["pills"]}"/>'
          f'<text x="{x}" y="{y - 23}" text-anchor="middle" font-family="{MONO}" font-size="11" fill="{t["pillt"]}">{esc(lab)}</text></g>')
    # signals: each project is fed by the skills it is actually built with
    TR = .17
    begins = [3.4 + LIGHT_ORDER.index(i) * STEP for i in range(6)]
    flashes, comets = [], []
    for o_i, proj in enumerate(PROJECTS):
        dst = L[3][o_i]
        srcs = [L[0][INPUTS.index(s)] for s in FEEDS[proj[0]]]
        if len(srcs) == 1:
            srcs = srcs * 2
        for s, src in enumerate(srcs[:2]):
            h2s = [n for n in L[2] if linked(n, dst)]
            h1s = [n for n in L[1] if linked(src, n) and any(linked(n, m) for m in h2s)]
            want1 = src[0] + (dst[0] - src[0]) * .35 + rnd.uniform(-60, 60)
            h1 = min(h1s, key=lambda n: abs(n[0] - want1))
            want2 = src[0] + (dst[0] - src[0]) * .7 + rnd.uniform(-60, 60)
            h2 = min([n for n in h2s if linked(h1, n)], key=lambda n: abs(n[0] - want2))
            path = [src, h1, h2, dst]
            d = f"M{src[0]} {src[1]} " + " ".join(curve(path[j], path[j + 1]) for j in range(3))
            b = begins[o_i] - .08 * s
            # a comet: a short bright dash that runs the path, with a spark at its head
            comets.append(f'<path d="{d}" fill="none" stroke="url(#lg)" stroke-width="2.2" stroke-linecap="round" pathLength="1" '
                          f'stroke-dasharray=".14 2" stroke-dashoffset=".14" opacity="0"{glow}>'
                          f'<animate attributeName="stroke-dashoffset" values=".14;-1;-1" keyTimes="0;{TR:.3f};1" dur="{CYCLE}s" begin="{b:.2f}s" repeatCount="indefinite"/>'
                          f'<animate attributeName="opacity" values="0;1;1;0;0" keyTimes="0;.01;{TR:.3f};{TR + .02:.3f};1" dur="{CYCLE}s" begin="{b:.2f}s" repeatCount="indefinite"/></path>')
            comets.append(f'<path d="{d}" fill="none" stroke="url(#lg)" stroke-width="1" opacity="0">'
                          f'<animate attributeName="opacity" values="0;.35;.35;0;0" keyTimes="0;.02;{TR:.3f};{TR + .1:.3f};1" dur="{CYCLE}s" begin="{b:.2f}s" repeatCount="indefinite"/></path>')
            comets.append(spark(d, b, t, glow, TR, 2.6))
            for step, (x, y) in enumerate(path[:3]):
                at = TR * step / 3
                flashes.append(f'<circle cx="{x}" cy="{y}" r="{12 if step == 0 else 9}" fill="url(#lg)" opacity="0" filter="url(#soft)">'
                               f'<animate attributeName="opacity" values="0;0;.95;0;0" keyTimes="0;{at:.3f};{at + .01:.3f};{at + .09:.3f};1" dur="{CYCLE}s" begin="{b:.2f}s" repeatCount="indefinite"/></circle>')
    o.extend(cards(t, live, begins, glow, TR))
    o.extend(flashes)
    o.extend(comets)
    for li in range(3):
        for (x, y) in L[li]:
            r = 5.5 if li == 0 else 4
            a(f'<g opacity="0">{fade(1.0 + li * .45, .6)}<circle cx="{x}" cy="{y}" r="{r}" fill="{t["bg"]}" stroke="{t["lit"] if li == 0 else t["cardmid"]}" stroke-width="1.3"/>'
              f'<circle cx="{x}" cy="{y}" r="{r - 3}" fill="{t["acc2"] if li == 0 else t["lit"]}"/></g>')
    o.extend(footer(t, live, f"{len(INPUTS)} skills in  ·  {len(PROJECTS)} projects out  ·  always learning"))
    return "\n".join(o)


def crop(body, box, label):
    x, y, w, h = box
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x} {y} {w} {h}" width="{w}" height="{h}" role="img" '
            f'aria-label="{esc(label)}">\n{body}\n</svg>\n')


def skills(t):
    h = 40 + len(SKILLS) * 46
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 {h}" width="900" height="{h}" role="img" aria-label="Skills">',
         f'<defs><pattern id="d" width="24" height="24" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r="1" fill="{t["dots"]}"/></pattern></defs>',
         f'<rect width="900" height="{h}" fill="{t["bg"]}"/><rect width="900" height="{h}" fill="url(#d)"/>']
    y, tt = 44, .2
    for label, items in SKILLS:
        o.append(f'<text x="36" y="{y + 5}" font-family="{MONO}" font-size="12" letter-spacing="1" fill="{t["sub"]}">{esc(label)}</text>')
        x = 170
        for it in items:
            w = len(it) * 7.8 + 34
            o.append(f'<g opacity="0">{fade(tt, .6)}<rect x="{x}" y="{y - 13}" width="{w:.0f}" height="28" rx="14" fill="{t["pill"]}" stroke="{t["pills"]}"/>'
                     f'<circle cx="{x + 14}" cy="{y + 1}" r="3" fill="{t["lit"]}"/>'
                     f'<text x="{x + 24}" y="{y + 5.5}" font-family="{MONO}" font-size="12.5" fill="{t["pn"]}">{esc(it)}</text></g>')
            x += w + 10
            tt += .04
        y += 46
    o.append('</svg>')
    return "\n".join(o) + "\n"


def pill_button(t, label, w=340):
    """Glowing pill used for the README's link buttons."""
    h = 56
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{esc(label)}">'
            f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="{(h - 2) / 2}" fill="{t["pill"]}" stroke="{t["lit"]}" stroke-opacity=".7">'
            f'<animate attributeName="stroke-opacity" values=".7;.25;.7" dur="3s" repeatCount="indefinite"/></rect>'
            f'<circle cx="30" cy="{h / 2}" r="5" fill="{t["acc2"]}"><animate attributeName="r" values="5;3.5;5" dur="1.6s" repeatCount="indefinite"/></circle>'
            f'<text x="48" y="{h / 2 + 5}" font-family="{MONO}" font-size="14.5" fill="{t["pn"]}"><tspan fill="{t["lit"]}">❯ </tspan>{esc(label)}</text>'
            '</svg>\n')


def ask_button(t):
    return pill_button(t, "ask my AI anything about me")


def build(style, palette, live):
    """Return {filename: svg text} for both modes."""
    out = {}
    for mode in ("dark", "light"):
        t = theme(palette, mode)
        body = (neural if style == "neural" else tree)(t, live)
        for part, box in CROPS.items():
            label = f"{NAME}: {PROJECTS[int(part) - 1][0]}" if part.isdigit() else f"{NAME} ({part})"
            out[f"tree-{mode}-{part}.svg"] = crop(body, box, label)
        out[f"stack-{mode}.svg"] = skills(t)
        out[f"ask-{mode}.svg"] = ask_button(t)
        out[f"portfolio-{mode}.svg"] = pill_button(t, "explore my portfolio ↗", 290)
    return out


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def main():
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets")
    os.makedirs(root, exist_ok=True)
    live = dict(stars={}, count=0, latest=None)
    if "--offline" not in sys.argv:
        try:
            live = fetch_live()
        except Exception as e:  # keep the last good look rather than fail the build
            print(f"live data unavailable: {e}", file=sys.stderr)
    files = build(arg("--style", STYLE), arg("--palette", PALETTE), live)
    for name, svg in files.items():
        with open(os.path.join(root, name), "w", encoding="utf-8") as f:
            f.write(svg)
    print("built", len(files), "files")


if __name__ == "__main__":
    main()
