#!/usr/bin/env python3
"""Build the animated hero for the profile README.

Two hero styles share one layout:
  tree    a circuit trace that grows from the name and branches into the projects
  neural  a neural network: skills fire through two hidden layers into the projects

Writes, for each mode (dark, light), a desktop picture, plus one phone picture (suffix -m) holding both modes:
  assets/hero-top-<mode>.svg        name and the network above the cards
  assets/hero-<n>-<mode>.svg        one card per project (n = 1..6, a 3 x 2 grid), each linked in the README
  assets/hero-footer-<mode>.svg     live status line
  assets/stack-<mode>.svg           skills card
  assets/stats-<mode>.svg           contribution stats (total, streaks, last 52 weeks)
plus the link buttons (ask, portfolio) and assets/projects.json, the projects picked on the last good run.
The README's hero block, between the hero:start and hero:end markers, is rewritten to match.

The six project cards pick themselves: every public repo is scored on how recently it was pushed,
its description, topics and stars, and the best six win. Add the topic "featured" to a repo to
force it in, "hide-from-profile" to keep it out.

All hero pieces are crops of one drawing, so they line up and share one animation timeline. Each
crop keeps only the elements it can show, so every file stays small and loads quickly. The phone
drawing has bigger type and lines; the README's <picture> tags pick it on narrow screens.

Usage: python scripts/build_tree.py [--style tree|neural] [--palette aurora|champagne|glacier] [--offline]
Standard library only, so the GitHub Action needs no installs.
"""
import html
import json
import os
import random
import re
import sys
import textwrap
import urllib.request
from datetime import date, datetime, timedelta, timezone

USER = "smoumita19"
NAME = "Moumita Sen"
ROLE = "SOFTWARE ENGINEER  ·  APPLIED AI  ·  FULL STACK"
STYLE = "neural"
PALETTE = "aurora"

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
ASSETS = os.path.join(ROOT, "assets")
README = os.path.join(ROOT, "README.md")

# ---------- which projects get a card ----------

CARD_COUNT = 6
FEATURE_TOPIC = "featured"           # a repo with this topic always gets a card
HIDE_TOPIC = "hide-from-profile"     # a repo with this topic never does
PINNED = ["aether", "promptcut", "distributed-job-engine"]  # always get a card, in any order
EXCLUDE = {USER, "allplat", "chat-with-pdf"}  # never shown: the cards are for the strongest engineering work
NOT_SHOWCASE = re.compile(r"clone|exercise|practice|course|assignment|tutorial|todo|30days|questions|odin|essentials"
                          r"|solutions?|problems?|leetcode|geeksforgeek|hackerrank|bootstrap", re.I)
# Hand-written card taglines. Repos not listed here get one cut from their GitHub description.
TAGLINES = {
    "aether": "voice Q&A for your notes",
    "promptcut": "cut LLM token waste",
    "cv-tailor": "tailor your CV per job",
    "mockio": "AI interview coach",
    "chat-with-pdf": "hybrid RAG for PDFs",
    "chroma": "recolor any website",
    "snapshot": "save pages offline",
    "distributed-job-engine": "lease-based scheduler",
    "allplat": "client company site",
}
# Used when the API can't be reached and no earlier pick is saved.
FALLBACK = [
    {"repo": "mockio", "lang": "typescript", "feeds": ["llms", "ts / js"]},
    {"repo": "chat-with-pdf", "lang": "python", "feeds": ["rag", "python"]},
    {"repo": "chroma", "lang": "typescript", "feeds": ["ts / js"]},
    {"repo": "snapshot", "lang": "javascript", "feeds": ["ts / js"]},
    {"repo": "distributed-job-engine", "lang": "java", "feeds": ["java", "spring boot"]},
    {"repo": "allplat", "lang": "typescript", "feeds": ["ts / js"]},
]

INPUTS = ["llms", "rag", "python", "ts / js", "java", "spring boot"]  # neural input layer
LANG_INPUT = {"python": "python", "jupyter notebook": "python", "typescript": "ts / js", "javascript": "ts / js",
              "html": "ts / js", "css": "ts / js", "vue": "ts / js", "svelte": "ts / js",
              "java": "java", "kotlin": "java"}
TOPIC_INPUT = [  # a word in the name, description or topics that marks a skill
    (re.compile(r"\b(llms?|gpt|openai|claude|agents?|ai|genai|ai-\w+|chatbot)\b", re.I), "llms"),
    (re.compile(r"\b(rag|retrieval|vector|embeddings?|langchain)\b", re.I), "rag"),
    (re.compile(r"\bspring", re.I), "spring boot"),
]

SKILLS = [
    ("ai & llms", ["Azure OpenAI", "OpenAI API", "RAG", "Agents", "Azure AI Search", "Claude Code"]),
    ("languages", ["Java", "Python", "SQL", "TypeScript", "JavaScript", "C#"]),
    ("frameworks", ["Spring Boot", "FastAPI", "Hibernate", ".NET", "Node.js", "Angular", "React"]),
    ("cloud & data", ["Azure", "Docker", "GitHub Actions", "PostgreSQL", "SQL Server", "Cosmos DB"]),
]

# Two accents per palette and mode; everything else is mixed from them and the page colour.
# Backgrounds match GitHub's own page colours so the sliced pieces join without seams.
PALETTES = {
    "aurora": {"dark": ("#a78bfa", "#ff4fd8"), "light": ("#6d28d9", "#db2777")},
    "champagne": {"dark": ("#d4b483", "#f3e2bf"), "light": ("#946c2c", "#b8893f")},
    "glacier": {"dark": ("#60a5fa", "#e0f2fe"), "light": ("#1d4ed8", "#0ea5e9")},
}

W = 900
CYCLE, STEP, TRAVEL = 9.0, 1.5, 0.13
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"
LIGHT_ORDER = [0, 2, 4, 1, 3, 5]  # the order the card slots light up in, spread across the grid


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


# ---------- live data ----------

def api(url, body=None):
    tok = os.environ.get("GITHUB_TOKEN")
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None,
                                 headers={"Accept": "application/vnd.github+json",
                                          **({"Authorization": f"Bearer {tok}"} if tok else {})})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def fetch_repos():
    return api(f"https://api.github.com/users/{USER}/repos?per_page=100&sort=pushed")


def tagline(r):
    """A card-sized tagline: the hand-written one, else the first clause of the description."""
    if r["name"] in TAGLINES:
        return TAGLINES[r["name"]]
    desc = re.sub(r"[^\w\s,.:;'()/&+-]", "", r.get("description") or "").strip()
    desc = re.split(r"(?<=\w)[.:;!?]\s|\s[-–—]\s|,\s", desc)[0].strip(" .")
    desc = re.sub(r"^(this (is|project|repository|repo|website|app)( is)?( used to| includes)? )?(an? |the )?", "", desc, flags=re.I)
    if len(desc) > 36:
        desc = desc[:36].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return (desc[:1].lower() + desc[1:]) if desc else (r.get("language") or "side").lower() + " project"


def feeds_for(r):
    """Which input skills feed a project: its language plus anything its words mention."""
    words = " ".join([r["name"].replace("-", " "), r.get("description") or "", " ".join(r.get("topics") or [])])
    out = [inp for rx, inp in TOPIC_INPUT if rx.search(words)]
    lang = LANG_INPUT.get((r.get("language") or "").lower())
    if lang and lang not in out:
        out.append(lang)
    out = sorted(out or ["ts / js"], key=INPUTS.index)
    return out[:2]


def score(r, now):
    """How worth showing a repo is. Recent, described, tagged and starred work wins."""
    months = (now - datetime.fromisoformat(r["pushed_at"].replace("Z", "+00:00"))).days / 30
    desc = r.get("description") or ""
    return (max(0.0, 12 - months / 3)                      # pushed this month: 12, three years ago: 0
            + min(len(r.get("topics") or []), 5) * .6
            + r["stargazers_count"] * 4 + r["forks_count"] * 2
            + (1 if r.get("homepage") else 0)
            + (1 if len(desc) > 40 else 0)
            + (1 if (r.get("language") or "").lower() in LANG_INPUT else 0)
            + (100 if FEATURE_TOPIC in (r.get("topics") or []) or r["name"] in PINNED else 0))


def pick_projects(repos):
    now = datetime.now(timezone.utc)
    pool = []
    for r in repos:
        topics = r.get("topics") or []
        if r["fork"] or r["archived"] or r.get("private") or r["name"] in EXCLUDE or HIDE_TOPIC in topics:
            continue
        if FEATURE_TOPIC not in topics and r["name"] not in PINNED and (not r.get("description") or NOT_SHOWCASE.search(r["name"])):
            continue
        pool.append(r)
    pool.sort(key=lambda r: (score(r, now), r["pushed_at"]), reverse=True)
    chosen = [dict(repo=r["name"], tag=tagline(r), lang=(r.get("language") or "code").lower(),
                   feeds=feeds_for(r), stars=r["stargazers_count"]) for r in pool[:CARD_COUNT]]
    return arrange(chosen)


def arrange(chosen):
    """Order cards for the 3 x 2 grid. Cards built from similar skills share a column, columns run
    left to right in the order of the input skills, and slots go top row first."""
    chosen = sorted(chosen, key=lambda p: sum(INPUTS.index(f) for f in p["feeds"]) / len(p["feeds"]))
    return chosen[0::2] + chosen[1::2]


def fetch_contributions():
    """Every contribution day since the account was made, through GraphQL (needs a token)."""
    if not os.environ.get("GITHUB_TOKEN"):
        raise RuntimeError("GITHUB_TOKEN not set")
    gql = "https://api.github.com/graphql"
    created = api(gql, {"query": 'query{user(login:"%s"){createdAt}}' % USER})["data"]["user"]["createdAt"]
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    parts = []
    for y in range(int(created[:4]), int(now[:4]) + 1):
        frm, to = max(f"{y}-01-01T00:00:00Z", created), min(f"{y}-12-31T23:59:59Z", now)
        parts.append(f'y{y}: contributionsCollection(from: "{frm}", to: "{to}") '
                     '{ contributionCalendar { weeks { contributionDays { date contributionCount } } } }')
    res = api(gql, {"query": 'query{user(login:"%s"){%s}}' % (USER, " ".join(parts))})
    if res.get("errors"):
        raise RuntimeError(res["errors"][0].get("message"))
    days = {}
    for col in res["data"]["user"].values():
        for w in col["contributionCalendar"]["weeks"]:
            for d in w["contributionDays"]:
                days[d["date"]] = d["contributionCount"]
    return streaks(days, date.fromisoformat(now[:10]))


def streaks(days, today):
    """Total, current and longest streak from {iso date: count}, like the usual streak cards."""
    first = date.fromisoformat(min(days))
    span = [(first + timedelta(n)) for n in range((today - first).days + 1)]
    count = [days.get(d.isoformat(), 0) for d in span]
    longest, run, best_end = 0, 0, None
    for d, c in zip(span, count):
        run = run + 1 if c else 0
        if run > longest:
            longest, best_end = run, d
    cur, i = 0, len(span) - 1
    if count[i] == 0:  # a streak is still alive until today is over
        i -= 1
    while i >= 0 and count[i]:
        cur, i = cur + 1, i - 1
    weeks = [sum(count[max(0, len(count) - 7 * (k + 1)):len(count) - 7 * k]) for k in range(52)][::-1]
    return dict(total=sum(count), first=first.isoformat(), cur=cur, longest=longest,
                long_end=best_end.isoformat() if best_end else None, weeks=weeks)


def load_json(name):
    try:
        with open(os.path.join(ASSETS, name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


# ---------- layouts ----------
# Every picture is drawn twice: once for desktop and once for phones. A phone shows the README about
# 360px wide, so the phone version uses about 2.2 times bigger type, thicker lines and taller cards.
# The README's <picture> tags pick the version that matches the screen.

def layout(mobile):
    if not mobile:
        L = dict(mobile=False, k=1.0,
                 name_y=78, name_size=40, adv=26, role_y=108, role_size=13, role_ls=3,
                 in_y=185, pill_font=11.5, pill_h=20, pill_char=7.2, pill_pad=22, pill_off=27, stagger=0,
                 l1=[(110 + 97 * i, 265) for i in range(8)], l2=[(135 + 105 * i, 345) for i in range(7)], reach=165,
                 top_h=410, row_h=128, card_dy=30, card_w=272, card_h=84,
                 name_font=14, name_lh=18, name_max=30, tag_font=11.5, tag_lh=15, tag_max=40, tag_lines=1,
                 lang_font=11, gap=5, foot_h=105, foot_font=13,
                 edge=.9, comet=2.2, thin=1, spark=2.6, r_in=5.5, r_hid=4, glow=3.2, soft=7, flash=(12, 9),
                 port_r=3.5, deco=1.6, rx=10)
    else:
        L = dict(mobile=True, k=2.2,
                 name_y=150, name_size=80, adv=52, role_y=212, role_size=24, role_ls=2,
                 in_y=420, pill_font=22, pill_h=40, pill_char=13.2, pill_pad=36, pill_off=42, stagger=62,
                 l1=[(120 + 132 * i, 545) for i in range(6)], l2=[(150 + 150 * i, 665) for i in range(5)], reach=200,
                 top_h=770, row_h=288, card_dy=44, card_w=276, card_h=214,
                 name_font=28, name_lh=34, name_max=16, tag_font=22, tag_lh=28, tag_max=20, tag_lines=2,
                 lang_font=22, gap=12, foot_h=190, foot_font=26,
                 edge=2, comet=4.6, thin=2, spark=5.5, r_in=11, r_hid=8, glow=6, soft=14, flash=(24, 18),
                 port_r=7, deco=3, rx=18)
    L["H"] = L["top_h"] + 2 * L["row_h"] + L["foot_h"]
    L["foot_y"] = L["top_h"] + 2 * L["row_h"]
    return L


def crops(L):
    """Where each piece of the hero sits: the top, six cards in a 3 x 2 grid, and the footer."""
    c = {"top": (0, 0, W, L["top_h"]), "footer": (0, L["foot_y"], W, L["foot_h"])}
    for s in range(CARD_COUNT):
        c[str(s + 1)] = (300 * (s % 3), L["top_h"] + (s // 3) * L["row_h"], 300, L["row_h"])
    return c


def card_top(L, s):
    """Centre of the top edge of the card in slot s (0..5)."""
    return 150 + 300 * (s % 3), L["top_h"] + (s // 3) * L["row_h"] + L["card_dy"]


# ---------- shared pieces ----------

def defs(t, L):
    return (f'<defs><pattern id="dots" width="24" height="24" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r="{L["k"]:.1f}" fill="{t["dots"]}"/></pattern>'
            f'<linearGradient id="lg" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="{W}" y2="0"><stop offset="0" stop-color="{t["acc"]}"/><stop offset="1" stop-color="{t["acc2"]}"/></linearGradient>'
            f'<filter id="glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="{L["glow"] if t["glow"] else L["glow"] * .6:.1f}" result="b"/>'
            '<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
            f'<filter id="soft" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="{L["soft"]}"/></filter></defs>'
            f'<rect width="{W}" height="{L["H"]}" fill="{t["bg"]}"/><rect width="{W}" height="{L["H"]}" fill="url(#dots)"/>')


def decode_name(t, L, start=.2):
    """The name resolves out of scrambled glyphs, one letter after another."""
    rnd = random.Random(19)
    glyphs = "01<>/{}#$%&*+=?ABCDEFGHJKLMNPQRSTUVWXYZ"
    adv, y = L["adv"], L["name_y"]
    x0 = 450 - adv * (len(NAME) - 1) / 2
    o = [f'<g font-family="{MONO}" font-size="{L["name_size"]}" font-weight="600" text-anchor="middle">']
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
    o.append(f'<g opacity="0">{fade(start + .07 * len(NAME) + .3, .8)}<text x="450" y="{L["role_y"]}" text-anchor="middle" font-family="{MONO}" '
             f'font-size="{L["role_size"]}" letter-spacing="{L["role_ls"]}" fill="{t["sub"]}">{esc(ROLE)}</text></g>')
    return "".join(o)  # one line: crop() keeps or drops whole lines


def split_name(repo, n):
    """A repo name on one line, or two lines broken at the hyphen nearest the middle."""
    if len(repo) <= n:
        return [repo]
    cuts = [i for i, c in enumerate(repo) if c in "-_"]
    cut = min(cuts, key=lambda i: abs(i - len(repo) / 2)) if cuts else n - 1
    return [s if len(s) <= n else s[:n - 1] + "…" for s in (repo[:cut + 1], repo[cut + 1:])]


def wrap(text, n, lines):
    out = textwrap.wrap(text, n) or [""]
    if len(out) > lines:
        out = out[:lines]
        out[-1] = out[-1][:n - 1].rstrip() + "…"
    return out


def cards(t, L, projects, begins, at):
    o = []
    for s, p in enumerate(projects):
        lx, y0 = card_top(L, s)
        cw, ch = L["card_w"], L["card_h"]
        x0 = lx - cw / 2
        stars = p.get("stars") or 0
        rows = ([(n, L["name_font"], L["name_lh"], t["pn"], ' font-weight="600"') for n in split_name(p["repo"], L["name_max"])]
                + [None]
                + [(s_, L["tag_font"], L["tag_lh"], t["pl"], "") for s_ in wrap(p["tag"], L["tag_max"], L["tag_lines"])]
                + [None]
                + [(p["lang"] + (f"  ★ {stars}" if stars else ""), L["lang_font"], L["tag_lh"], t["lang"], "")])
        total = sum(r[2] if r else L["gap"] for r in rows)
        cur = y0 + (ch - total) / 2
        text = []
        for r in rows:
            if not r:
                cur += L["gap"]
                continue
            txt, size, lh, fill, extra = r
            text.append(f'<text x="{lx}" y="{cur + lh * .78:.1f}" text-anchor="middle" font-family="{MONO}" font-size="{size}"{extra} fill="{fill}">{esc(txt)}</text>')
            cur += lh
        b = begins[s]
        o.append(f'<g opacity="0">{fade(2.2 + .1 * s)}'
                 f'<rect x="{x0}" y="{y0}" width="{cw}" height="{ch}" rx="{L["rx"]}" fill="url(#lg)" opacity="0" filter="url(#soft)">'
                 f'{pulse("opacity", "0;0;%s;.05;0" % t["halo"], b, at)}</rect>'
                 f'<rect x="{x0}" y="{y0}" width="{cw}" height="{ch}" rx="{L["rx"]}" fill="{t["card"]}" stroke="{t["cards"]}" stroke-width="{L["thin"]}">'
                 f'{pulse("stroke", ";".join(t[k] for k in ("cards", "cards", "cardhi", "cardmid", "cards")), b, at)}</rect>'
                 f'<circle cx="{lx}" cy="{y0}" r="{L["port_r"]}" fill="{t["bg"]}" stroke="{t["lit"]}" stroke-width="{L["thin"]}"/>'
                 + "".join(text) + '</g>')
    return o


def connectors(t, L):
    """A short trace from each top-row card down to the card below it."""
    o = []
    for c in range(3):
        x, y1 = card_top(L, c)
        _, y2 = card_top(L, c + 3)
        o.append(f'<path d="M{x} {y1 + L["card_h"]} V{y2}" pathLength="1" stroke-dasharray="1" stroke-dashoffset="1" fill="none" '
                 f'stroke="{t["trace"]}" stroke-width="{L["deco"]}">{draw(2.4 + .1 * c, 1)}</path>')
    return o


def footer(t, L, live, idle):
    """Status line under the cards; on phones it takes two lines so it stays readable."""
    y0, k = L["foot_y"], L["k"]
    if live.get("latest"):
        repo, when = live["latest"]
        repo = repo if len(repo) <= 30 else repo[:29] + "…"
        parts = [f"latest push: {repo}", ago(when)] + ([f"{live['count']} public repos"] if live.get("count") else [])
        lines = ([f"{parts[2]}  ·  {parts[0]}, {parts[1]}"] if len(parts) > 2 else [f"{parts[0]}, {parts[1]}"]) if not L["mobile"] \
            else [parts[0], "  ·  ".join(parts[1:])]
    else:
        lines = ["  ·  ".join(x for x in idle if x)] if not L["mobile"] else [x for x in idle if x]
    deco = [f"M0 {y0 + 65 * k:.0f} H{40 * k:.0f} L{70 * k:.0f} {y0 + 35 * k:.0f} H{130 * k:.0f}",
            f"M900 {y0 + 65 * k:.0f} H{900 - 40 * k:.0f} L{900 - 70 * k:.0f} {y0 + 35 * k:.0f} H{900 - 130 * k:.0f}"]
    if L["mobile"]:  # under the text, so the long lines have room
        deco = [d.replace(f"{y0 + 65 * k:.0f}", f"{y0 + 165:.0f}").replace(f"{y0 + 35 * k:.0f}", f"{y0 + 135:.0f}") for d in deco]
    o = [f'<path d="{d}" pathLength="1" stroke-dasharray="1" stroke-dashoffset="1" fill="none" stroke="{t["deco"]}" stroke-width="{L["deco"]}">{draw(1 + .2 * i)}</path>'
         for i, d in enumerate(deco)]
    lh = L["foot_font"] * 1.6
    y = y0 + (55 if not L["mobile"] else 70)
    for n, line in enumerate(lines):
        first, last = n == 0, n == len(lines) - 1
        o.append(f'<g opacity="0">{fade(2.8 + .15 * n)}<text x="450" y="{y + n * lh:.0f}" text-anchor="middle" font-family="{MONO}" font-size="{L["foot_font"]}" fill="{t["pl"]}">'
                 + (f'<tspan fill="{t["lit"]}">❯</tspan> ' if first else '') + esc(line)
                 + (f'<tspan fill="{t["lit"]}"> ▍<animate attributeName="opacity" values="1;0" dur="1.1s" calcMode="discrete" repeatCount="indefinite"/></tspan>' if last else '')
                 + '</text></g>')
    return o


def input_pills(t, L, xs, labels, y):
    """Labels above the input neurons; on phones every other one sits higher so they don't collide."""
    o = []
    for i, (x, lab) in enumerate(zip(xs, labels)):
        w = len(lab) * L["pill_char"] + L["pill_pad"]
        cy = y - L["pill_off"] - L["stagger"] * (i % 2)
        lead = (f'<line x1="{x}" y1="{cy + L["pill_h"] / 2}" x2="{x}" y2="{y - L["r_in"]}" stroke="{t["pills"]}" stroke-width="{L["thin"]}"/>'
                if L["stagger"] and i % 2 else "")
        o.append(f'<g opacity="0">{fade(.9 + .08 * i, .8)}{lead}<rect x="{x - w / 2:.1f}" y="{cy - L["pill_h"] / 2}" width="{w:.1f}" height="{L["pill_h"]}" '
                 f'rx="{L["pill_h"] / 2}" fill="{t["pill"]}" stroke="{t["pills"]}" stroke-width="{L["thin"]}"/>'
                 f'<text x="{x}" y="{cy + L["pill_font"] * .35:.1f}" text-anchor="middle" font-family="{MONO}" font-size="{L["pill_font"]}" fill="{t["pillt"]}">{esc(lab)}</text></g>')
    return o


def signal(t, L, d, b, travel, glow):
    """A comet: a short bright dash that runs the path, a faint trail, and a spark at its head."""
    return [f'<path d="{d}" fill="none" stroke="url(#lg)" stroke-width="{L["comet"]}" stroke-linecap="round" pathLength="1" '
            f'stroke-dasharray=".14 2" stroke-dashoffset=".14" opacity="0"{glow}>'
            f'<animate attributeName="stroke-dashoffset" values=".14;-1;-1" keyTimes="0;{travel:.3f};1" dur="{CYCLE}s" begin="{b:.2f}s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="0;1;1;0;0" keyTimes="0;.01;{travel:.3f};{travel + .02:.3f};1" dur="{CYCLE}s" begin="{b:.2f}s" repeatCount="indefinite"/></path>',
            f'<path d="{d}" fill="none" stroke="url(#lg)" stroke-width="{L["thin"]}" opacity="0">'
            f'<animate attributeName="opacity" values="0;.35;.35;0;0" keyTimes="0;.02;{travel:.3f};{travel + .1:.3f};1" dur="{CYCLE}s" begin="{b:.2f}s" repeatCount="indefinite"/></path>',
            spark(d, b, t, glow, travel, L["spark"])]


# ---------- hero styles ----------

def tree(t, L, live):
    """A circuit trace grows from the name and branches down into the three card columns."""
    glow = ' filter="url(#glow)"'
    projects, k = live["projects"], L["k"]
    o = [defs(t, L)]
    a = o.append
    hub = L["role_y"] + 42 * k
    for i, d in enumerate([f"M0 {hub - 30 * k:.0f} H{60 * k:.0f} L{90 * k:.0f} {hub:.0f} H{160 * k:.0f}",
                           f"M900 {hub - 30 * k:.0f} H{900 - 60 * k:.0f} L{900 - 90 * k:.0f} {hub:.0f} H{900 - 160 * k:.0f}"]):
        a(f'<path d="{d}" pathLength="1" stroke-dasharray="1" stroke-dashoffset="1" fill="none" stroke="{t["deco"]}" stroke-width="{L["deco"]}">{draw(.3 + .15 * i)}</path>')
    a(decode_name(t, L))
    split = hub + 55 * k
    paths = []
    for s in range(len(projects)):
        x, y = card_top(L, s)
        d = f"M450 {hub:.0f} V{split:.0f} H{x} V{card_top(L, s % 3)[1]}" + (f" V{y}" if s >= 3 else "")
        paths.append(d)
        if s < 3:
            a(f'<path d="{d}" pathLength="1" stroke-dasharray="1" stroke-dashoffset="1" fill="none" stroke="{t["trace"]}" '
              f'stroke-width="{L["deco"]}" stroke-linecap="round" stroke-linejoin="round">{draw(.9 + .12 * s)}</path>')
    a(f'<g opacity="0">{fade(.6)}<circle cx="450" cy="{hub:.0f}" r="{9 * k:.0f}" fill="none" stroke="{t["lit"]}" opacity=".35"/>'
      f'<circle cx="450" cy="{hub:.0f}" r="{4 * k:.0f}" fill="url(#lg)"{glow}><animate attributeName="opacity" values="1;.45;1" dur="4s" repeatCount="indefinite"/></circle></g>')
    labels = [" / ".join(dict.fromkeys(projects[c]["lang"].split() + projects[c + 3]["lang"].split())).upper()[:18] for c in range(3)]
    o.extend(connectors(t, L))
    begins = [3.0 + LIGHT_ORDER.index(s) * STEP for s in range(CARD_COUNT)]
    o.extend(cards(t, L, projects, begins, TRAVEL))
    for s, d in enumerate(paths):
        o.extend(signal(t, L, d, begins[s], TRAVEL, glow))
    mid = (split + card_top(L, 0)[1]) / 2
    o.extend(input_pills(t, dict(L, stagger=0, pill_off=-L["pill_h"] / 2 + L["pill_h"] / 2), [150, 450, 750], labels, mid))
    o.extend(footer(t, L, live, (f"current flowing through {len(projects)} repos", "")))
    return "\n".join(o)


def curve(p, q):
    (x1, y1), (x2, y2) = p, q
    m = (y1 + y2) / 2
    return f"C{x1} {m:.0f} {x2} {m:.0f} {x2} {y2}"


def neural(t, L, live):
    """Skills (input layer) fire through two hidden layers into the projects built with them."""
    glow = ' filter="url(#glow)"'
    projects = live["projects"]
    rnd = random.Random(11)
    ports = [card_top(L, c) for c in range(3)]  # each column of cards is fed through its top card
    layers = [[(125 + 130 * i, L["in_y"]) for i in range(len(INPUTS))], L["l1"], L["l2"], ports]
    reach = L["reach"]

    def linked(p, q):
        return abs(p[0] - q[0]) <= reach

    o = [defs(t, L)]
    a = o.append
    a(decode_name(t, L))
    # sparse, curved synapses: each neuron reaches only its neighbours in the next layer
    k = 0
    for li in range(3):
        for p in layers[li]:
            for q in layers[li + 1]:
                if linked(p, q):
                    a(f'<path d="M{p[0]} {p[1]} {curve(p, q)}" fill="none" pathLength="1" stroke-dasharray="1" stroke-dashoffset="1" '
                      f'stroke="{t["edge"]}" stroke-width="{L["edge"]}">{draw(1.0 + li * .45 + (k % 11) * .03, 1.2)}</path>')
                    k += 1
    o.extend(input_pills(t, L, [p[0] for p in layers[0]], INPUTS, L["in_y"]))
    o.extend(connectors(t, L))
    # signals: each project is fed by the skills it is actually built with
    TR = .17
    begins = [3.4 + LIGHT_ORDER.index(s) * STEP for s in range(CARD_COUNT)]
    flashes, over, under = [], [], []
    for s, proj in enumerate(projects):
        dst = ports[s % 3]
        srcs = [layers[0][INPUTS.index(f)] for f in proj["feeds"]]
        if len(srcs) == 1:
            srcs = srcs * 2
        for n, src in enumerate(srcs[:2]):
            h2s = [h for h in layers[2] if linked(h, dst)]
            # a skill far from its card has no linked route; let it take the nearest neurons anyway
            h1s = [h for h in layers[1] if linked(src, h) and any(linked(h, m) for m in h2s)] or layers[1]
            want1 = src[0] + (dst[0] - src[0]) * .35 + rnd.uniform(-60, 60)
            h1 = min(h1s, key=lambda h: abs(h[0] - want1))
            want2 = src[0] + (dst[0] - src[0]) * .7 + rnd.uniform(-60, 60)
            h2 = min([h for h in h2s if linked(h1, h)] or h2s, key=lambda h: abs(h[0] - want2))
            path = [src, h1, h2, dst]
            d = f"M{src[0]} {src[1]} " + " ".join(curve(path[j], path[j + 1]) for j in range(3))
            if s >= 3:  # bottom-row cards: the signal runs on through the card above
                d += f" V{card_top(L, s)[1]}"
            b = begins[s] - .08 * n
            (over if s < 3 else under).extend(signal(t, L, d, b, TR, glow))
            for step, (x, y) in enumerate(path[:3]):
                at = TR * step / 3
                flashes.append(f'<circle cx="{x}" cy="{y}" r="{L["flash"][0] if step == 0 else L["flash"][1]}" fill="url(#lg)" opacity="0" filter="url(#soft)">'
                               f'<animate attributeName="opacity" values="0;0;.95;0;0" keyTimes="0;{at:.3f};{at + .01:.3f};{at + .09:.3f};1" dur="{CYCLE}s" begin="{b:.2f}s" repeatCount="indefinite"/></circle>')
    o.extend(flashes)
    o.extend(under)  # drawn before the cards, so they pass behind the top row
    o.extend(cards(t, L, projects, begins, TR))
    o.extend(over)
    for li in range(3):
        for (x, y) in layers[li]:
            r = L["r_in"] if li == 0 else L["r_hid"]
            a(f'<g opacity="0">{fade(1.0 + li * .45, .6)}<circle cx="{x}" cy="{y}" r="{r}" fill="{t["bg"]}" stroke="{t["lit"] if li == 0 else t["cardmid"]}" stroke-width="{1.3 * L["k"]:.1f}"/>'
              f'<circle cx="{x}" cy="{y}" r="{r * .45:.1f}" fill="{t["acc2"] if li == 0 else t["lit"]}"/></g>')
    o.extend(footer(t, L, live, (f"{len(INPUTS)} skills in  ·  {len(projects)} projects out", "always learning")))
    return "\n".join(o)


# ---------- cropping ----------

TAG = re.compile(r"<(\w+)\b([^>]*)>")
ATTR = re.compile(r'([\w-]+)="([^"]*)"')
ARITY = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6}
PAD = 24  # room for glow and blur filters around an element


def path_points(d):
    """Endpoints and control points of a path; a bezier never leaves their hull."""
    pts, cur, cmd, buf = [], (0.0, 0.0), None, []
    for tok in re.findall(r"[A-Za-z]|-?\d*\.?\d+", d):
        if tok.isalpha():
            cmd, buf = tok.upper(), []
            continue
        if cmd not in ARITY:
            continue
        buf.append(float(tok))
        if len(buf) < ARITY[cmd]:
            continue
        if cmd == "H":
            cur = (buf[0], cur[1])
        elif cmd == "V":
            cur = (cur[0], buf[0])
        else:
            pts += [(buf[j], buf[j + 1]) for j in range(0, len(buf) - 2, 2)]
            cur = (buf[-2], buf[-1])
        pts.append(cur)
        buf = []
    return pts


def extent(line):
    """Rough bounding box of one line of drawing, or None if it has no geometry."""
    pts, size = [], 14.0
    for m in TAG.finditer(line):
        tag, a = m.group(1), dict(ATTR.findall(m.group(2)))
        n = lambda k, dflt=0.0: float(a.get(k, dflt))  # noqa: E731
        size = n("font-size", size)
        if tag == "path" and "d" in a:
            pts += path_points(a["d"])
        elif tag == "animateMotion" and "path" in a:
            pts += path_points(a["path"])
        elif tag == "rect" and "x" in a:
            pts += [(n("x"), n("y")), (n("x") + n("width"), n("y") + n("height"))]
        elif tag == "circle" and "cx" in a:
            r = n("r")
            pts += [(n("cx") - r, n("cy") - r), (n("cx") + r, n("cy") + r)]
        elif tag == "text":
            words = html.unescape(re.sub(r"<[^>]+>", "", line[m.end():].split("</text>")[0]))
            half = len(words) * size * .33 + size
            pts += [(n("x") - half, n("y") - size), (n("x") + half, n("y") + size * .4)]
    if not pts:
        return None
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs) - PAD, min(ys) - PAD, max(xs) + PAD, max(ys) + PAD


def crop(body, box, label):
    """One slice of the drawing, keeping only the lines that can show inside it."""
    x, y, w, h = box
    keep = []
    for line in body.split("\n"):
        e = extent(line) if not line.startswith("<defs") else None
        if e is None or (e[0] < x + w and e[2] > x and e[1] < y + h and e[3] > y):
            keep.append(line)
    inner = "\n".join(keep)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x} {y} {w} {h}" width="{w}" height="{h}" role="img" '
            f'aria-label="{esc(label)}">\n{inner}\n</svg>\n')


# ---------- other cards ----------

def skills(t, mobile):
    """Skill pills by group. Desktop puts the label beside its pills; phones put it above and wrap."""
    k = 1.84 if mobile else 1
    font, ph, step = 12.5 * k, 28 * k, 46 * k
    o, y, tt = [], 44 * k, .2
    for label, items in SKILLS:
        if mobile:
            o.append(f'<text x="40" y="{y:.0f}" font-family="{MONO}" font-size="{22}" letter-spacing="2" fill="{t["sub"]}">{esc(label.upper())}</text>')
            y += 50
            x0 = x = 40
        else:
            o.append(f'<text x="36" y="{y + 5}" font-family="{MONO}" font-size="12" letter-spacing="1" fill="{t["sub"]}">{esc(label)}</text>')
            x0 = x = 170
        for it in items:
            w = len(it) * font * .62 + 34 * k
            if x + w > W - 30:
                x, y = x0, y + ph + 14 * k
            o.append(f'<g opacity="0">{fade(tt, .6)}<rect x="{x:.0f}" y="{y - ph / 2:.0f}" width="{w:.0f}" height="{ph:.0f}" rx="{ph / 2:.0f}" fill="{t["pill"]}" stroke="{t["pills"]}" stroke-width="{k:.1f}"/>'
                     f'<circle cx="{x + 14 * k:.0f}" cy="{y:.0f}" r="{3 * k:.1f}" fill="{t["lit"]}"/>'
                     f'<text x="{x + 24 * k:.0f}" y="{y + font * .36:.1f}" font-family="{MONO}" font-size="{font:.1f}" fill="{t["pn"]}">{esc(it)}</text></g>')
            x += w + 10 * k
            tt += .04
        y += step + (30 if mobile else 0)
    h = round(y - step + 40 * k)
    head = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {h}" width="{W}" height="{h}" role="img" aria-label="Skills">',
            f'<defs><pattern id="d" width="24" height="24" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r="{k:.1f}" fill="{t["dots"]}"/></pattern></defs>',
            f'<rect width="{W}" height="{h}" fill="{t["bg"]}"/><rect width="{W}" height="{h}" fill="url(#d)"/>']
    return "\n".join(head + o + ['</svg>']) + "\n"


def nice_date(iso):
    d = date.fromisoformat(iso)
    return f"{d:%b} {d.day}, {d.year}"


def stats_card(t, s, mobile):
    """Total contributions, current and longest streak, and a strip of the last 52 weeks."""
    k = 2.1 if mobile else 1
    h = round(190 * k)
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {h}" width="{W}" height="{h}" role="img" '
         f'aria-label="{s["total"]} contributions, current streak {s["cur"]} days, longest streak {s["longest"]} days">',
         f'<defs><pattern id="d" width="24" height="24" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r="{k:.1f}" fill="{t["dots"]}"/></pattern>'
         f'<linearGradient id="lg" gradientUnits="userSpaceOnUse" x1="60" y1="0" x2="840" y2="0"><stop offset="0" stop-color="{t["acc"]}"/><stop offset="1" stop-color="{t["acc2"]}"/></linearGradient></defs>',
         f'<rect width="{W}" height="{h}" fill="{t["bg"]}"/><rect width="{W}" height="{h}" fill="url(#d)"/>']
    small_s = 10.5 * k if not mobile else 20
    blocks = [
        (150, f'{s["total"]:,}', "CONTRIBUTIONS", f'since {nice_date(s["first"])}'),
        (450, f'{s["cur"]}', "CURRENT STREAK", "days in a row" if s["cur"] != 1 else "day, and counting"),
        (750, f'{s["longest"]}', "LONGEST STREAK", "still going" if s["cur"] and s["cur"] == s["longest"] else
         f'ended {nice_date(s["long_end"])}' if s.get("long_end") else "days"),
    ]
    for i, (x, big, label, small) in enumerate(blocks):
        hi = i == 1
        o.append(f'<g opacity="0">{fade(.2 + .15 * i, .8)}'
                 + (f'<circle cx="{x}" cy="{58 * k:.0f}" r="{38 * k:.0f}" fill="none" stroke="url(#lg)" stroke-width="{2 * k:.1f}" opacity=".8"/>' if hi else '')
                 + f'<text x="{x}" y="{(70 if hi else 66) * k:.0f}" text-anchor="middle" font-family="{MONO}" font-size="{(30 if hi else 32) * k:.0f}" font-weight="600" '
                   f'fill="{t["pillt"] if hi else t["name"]}">{esc(big)}</text>'
                   f'<text x="{x}" y="{118 * k:.0f}" text-anchor="middle" font-family="{MONO}" font-size="{11 * k:.1f}" letter-spacing="{2 if not mobile else 1}" fill="{t["lit"]}">{esc(label)}</text>'
                   f'<text x="{x}" y="{136 * k:.0f}" text-anchor="middle" font-family="{MONO}" font-size="{small_s:.1f}" fill="{t["pl"]}">{esc(small)}</text></g>')
    for x in (300, 600):
        o.append(f'<line x1="{x}" y1="{30 * k:.0f}" x2="{x}" y2="{130 * k:.0f}" stroke="{t["edge"]}" stroke-width="{k:.1f}"/>')
    peak = max(s["weeks"]) or 1
    bw, gap, x0, base = 13, 2, 60, h - 12 * k
    for n_, n in enumerate(s["weeks"]):
        bh = (3 + 22 * n / peak) * k
        o.append(f'<rect x="{x0 + n_ * (bw + gap)}" y="{base - bh:.1f}" width="{bw}" height="{bh:.1f}" rx="2" '
                 f'fill="{"url(#lg)" if n else t["pill"]}" opacity="0">{fade(.6 + .02 * n_, .5)}</rect>')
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


def both_themes(light, dark):
    """One SVG holding the light and the dark drawing; CSS inside it shows the one the device wants.
    Used for the phone pictures, whose <source> can't name a colour scheme (see picture())."""
    head, rest = light.split(">", 1)
    inner_l = rest.rsplit("</svg>", 1)[0]
    inner_d = dark.split(">", 1)[1].rsplit("</svg>", 1)[0]
    inner_d = re.sub(r'id="([\w-]+)"', r'id="d-\1"', inner_d).replace("url(#", "url(#d-")
    return (f"{head}><style>.D{{display:none}}@media (prefers-color-scheme: dark){{.L{{display:none}}.D{{display:inline}}}}</style>"
            f'<g class="L">{inner_l}</g><g class="D">{inner_d}</g></svg>\n')


def build(style, palette, live):
    """Return {filename: svg text}. Desktop pictures come in -dark and -light; each phone picture
    (-m) holds both themes in one file."""
    out, phone = {}, {}
    for mode in ("dark", "light"):
        t = theme(palette, mode)
        for mobile in (False, True):
            L = layout(mobile)
            dest = phone.setdefault(mode, {}) if mobile else out
            sfx = "" if mobile else f"-{mode}"
            body = (neural if style == "neural" else tree)(t, L, live)
            for part, box in crops(L).items():
                if part.isdigit():
                    p = live["projects"][int(part) - 1]
                    label = f'{p["repo"]}: {p["tag"]}'
                else:
                    label = f"{NAME} ({part})"
                dest[f"hero-{part}{sfx}.svg"] = crop(body, box, label)
            dest[f"stack{sfx}.svg"] = skills(t, mobile)
            if live.get("stats"):
                dest[f"stats{sfx}.svg"] = stats_card(t, live["stats"], mobile)
        out[f"ask-{mode}.svg"] = pill_button(t, "ask my AI anything about me")
        out[f"portfolio-{mode}.svg"] = pill_button(t, "explore my portfolio ↗", 290)
    for name in phone["light"]:
        out[name.replace(".svg", "-m.svg")] = both_themes(phone["light"][name], phone["dark"][name])
    return out


# ---------- README ----------

HERO_START, HERO_END = "<!-- hero:start -->", "<!-- hero:end -->"
PHONE = "(max-width: 767px)"  # GitHub's own breakpoint: below it the profile is one column


def picture(name, width, alt):
    """A <picture> that serves the phone or desktop drawing, dark or light.

    GitHub wraps every <picture> in its own <themed-picture> element, which rewrites any media
    query that mentions prefers-color-scheme so it follows the GitHub theme, and drops whatever
    else the query said. So the phone source names only the width, and the phone file picks its
    theme with CSS inside it."""
    a = "./assets/"
    return (f'<picture><source media="{PHONE}" srcset="{a}{name}-m.svg">'
            f'<source media="(prefers-color-scheme: dark)" srcset="{a}{name}-dark.svg">'
            f'<img src="{a}{name}-light.svg" width="{width}" alt="{esc(alt)}"></picture>')


def readme_hero(projects):
    """The README's hero: the top, six linked cards in two rows of three, and the footer."""
    slot = [f'<a href="https://github.com/{USER}/{p["repo"]}">{picture(f"hero-{i}", "33.33%", p["repo"] + ": " + p["tag"])}</a>'
            for i, p in enumerate(projects, 1)]
    return (f'{HERO_START}\n<p align="center">{picture("hero-top", "100%", f"{NAME}, full-stack software engineer, applied AI")}<br>'
            + "".join(slot[:3]) + "<br>" + "".join(slot[3:]) + "<br>"
            + picture("hero-footer", "100%", "latest activity") + f'</p>\n{HERO_END}')


def update_readme(projects):
    try:
        with open(README, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return False
    pat = re.compile(re.escape(HERO_START) + ".*?" + re.escape(HERO_END), re.S)
    if not pat.search(text):
        print("README has no hero markers; left it alone", file=sys.stderr)
        return False
    new = pat.sub(lambda _: readme_hero(projects), text)
    if new != text:
        with open(README, "w", encoding="utf-8") as f:
            f.write(new)
    return True


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def main():
    os.makedirs(ASSETS, exist_ok=True)
    live = dict(count=0, latest=None, projects=None, stats=None)
    if "--offline" not in sys.argv:
        try:
            repos = fetch_repos()
            own = [r for r in repos if not r["fork"] and r["name"] != USER]
            latest = max(own, key=lambda r: r["pushed_at"]) if own else None
            live.update(count=len(own), latest=(latest["name"], latest["pushed_at"]) if latest else None,
                        projects=pick_projects(repos) or None)
        except Exception as e:  # keep the last good look rather than fail the build
            print(f"repo data unavailable: {e}", file=sys.stderr)
        try:
            live["stats"] = fetch_contributions()
        except Exception as e:  # the stats card keeps its last good version
            print(f"contribution data unavailable: {e}", file=sys.stderr)
    if not live["projects"] or len(live["projects"]) < CARD_COUNT:
        saved = load_json("projects.json")
        live["projects"] = saved if saved and len(saved) == CARD_COUNT else \
            arrange([dict(p, tag=TAGLINES.get(p["repo"], p["repo"]), stars=0) for p in FALLBACK])
    if not live["stats"] and not os.path.exists(os.path.join(ASSETS, "stats-dark.svg")):
        live["stats"] = dict(total=0, first=date.today().isoformat(), cur=0, longest=0, long_end=None, weeks=[0] * 52)
    files = build(arg("--style", STYLE), arg("--palette", PALETTE), live)
    files["projects.json"] = json.dumps(live["projects"], indent=2) + "\n"
    for name, text in files.items():
        with open(os.path.join(ASSETS, name), "w", encoding="utf-8") as f:
            f.write(text)
    update_readme(live["projects"])
    print("built", len(files), "files:", ", ".join(p["repo"] for p in live["projects"]))


if __name__ == "__main__":
    main()
