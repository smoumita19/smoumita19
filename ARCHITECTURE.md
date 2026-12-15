# Architecture

This profile looks like one animated picture. Under the hood it's a small static-site pipeline: a Python script draws SVGs, a GitHub Action redraws them every day with live data, and the README stitches the pieces together so each project is clickable.

```mermaid
flowchart LR
    A[GitHub API<br/>repos, stars, pushes] -->|daily, 06:00 IST| B[GitHub Action<br/>refresh-tree.yml]
    B --> C[scripts/build_tree.py]
    C --> D[assets/*.svg<br/>dark + light]
    D --> E[README.md<br/>picture + link tags]
    E --> F[github.com/smoumita19]
```

## The pieces

| Path | What it does |
| --- | --- |
| `scripts/build_tree.py` | Draws every SVG. Standard library only, so the Action needs no installs. |
| `assets/` | The generated images: the hero in slices, the skills card and the link buttons, each in a dark and a light version. |
| `.github/workflows/refresh-tree.yml` | Runs the script daily, on manual dispatch and whenever the script changes, then commits the assets if anything changed. |
| `README.md` | Places the images. It doesn't hold any drawing logic. |

## How the hero works

**One drawing, many slices.** GitHub shows SVGs through `<img>`, so links *inside* an SVG can't be clicked. The script draws the whole hero once, then exports it nine times with different `viewBox` crops: the top (name and network), six project cards and the footer. The README wraps each card slice in its own `<a>`, so every card links to its repo, and the slices line up into one seamless picture.

**Animation without JavaScript.** GitHub strips scripts and most CSS from SVGs it shows as images, but SMIL animation (`<animate>`, `<animateMotion>`, `<set>`) still runs. Everything moves with SMIL: the name decoding out of scrambled glyphs, the network drawing itself, and the comets of signal travelling along curved synapses. All slices share one timeline, so they stay in sync.

**A network that means something.** Inputs are real skills (LLMs, RAG, Python, TS/JS, Java, Spring Boot). `FEEDS` maps each project to the skills it's built with, and every signal path starts at one of those skills. It then hops through the hidden-layer neurons nearest its route and ends at that project's card, which lights up when the signal arrives.

**Light and dark.** Each asset is built twice from one palette (two accent colours, with everything else mixed from them). The README uses `<picture>` with `prefers-color-scheme`, so visitors get the version that matches their GitHub theme. Backgrounds match GitHub's own page colours, so the slices join without seams.

**Live data.** On each run the script asks the GitHub API for stars and the most recently pushed repo, and writes them into the cards and the footer. If the API is unreachable, it keeps the last good look instead of failing the build.

## Changing things

```bash
python scripts/build_tree.py --offline                                       # rebuild without calling the API
python scripts/build_tree.py --style tree --palette champagne --offline     # try another look
```

- **Projects:** edit `PROJECTS` (repo, tagline, language) and `FEEDS`. The README's card links follow the same order.
- **Look:** `STYLE` is `neural` or `tree`. `PALETTE` is `aurora`, `champagne` or `glacier`. Add a palette with two hex colours per mode.
- **Skills card:** edit `SKILLS`.
