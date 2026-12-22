# Architecture

This profile looks like one animated picture. Under the hood it's a small static-site pipeline: a Python script draws SVGs, a GitHub Action redraws them every day with live data, and the README stitches the pieces together so each project is clickable.

```mermaid
flowchart LR
    A[GitHub API<br/>repos, pushes, contributions] -->|daily, 06:00 IST| B[GitHub Action<br/>refresh-tree.yml]
    B --> C[scripts/build_tree.py]
    C --> D[assets/*.svg<br/>dark + light]
    C --> E[README.md<br/>picture + link tags]
    D --> E
    E --> F[github.com/smoumita19]
```

## The pieces

| Path | What it does |
| --- | --- |
| `scripts/build_tree.py` | Draws every SVG. Standard library only, so the Action needs no installs. |
| `assets/` | The generated images: the hero in slices, the skills and stats cards and the link buttons. Each comes in dark and light, and all but the buttons also have a phone version (`-m`, both themes in one file). |
| `.github/workflows/refresh-tree.yml` | Runs the script daily, on manual dispatch and whenever the script changes, then commits the assets if anything changed. |
| `assets/projects.json` | The six projects picked on the last good run, reused if the API is down. |
| `README.md` | Places the images. The script rewrites only the hero block between the `hero:start` and `hero:end` markers. |

## How the hero works

**One drawing, many slices.** GitHub shows SVGs through `<img>`, so links *inside* an SVG can't be clicked. The script draws the whole hero once, then exports it in pieces with different `viewBox` crops: the top (name and network), six project cards in a 3 × 2 grid and the footer. The README wraps each card slice in its own `<a>`, so every card links to its repo, and the slices line up into one seamless picture. Cards built from similar skills share a column, and the signal for a bottom card runs on through the card above it.

**Phones get their own drawing.** On a phone the README is about 360px wide, so a 900px drawing would shrink its text to 4 or 5 pixels. Every picture is therefore drawn twice: the desktop version, and a phone version (`-m`) with about 2.2 times bigger type, thicker lines, taller cards and a two-line footer. Each `<picture>` lists a `(max-width: 767px)` source first, so a phone downloads only the phone version. That source can't also mention `prefers-color-scheme`: GitHub wraps every `<picture>` in a `<themed-picture>` element that rewrites any such query to follow the GitHub theme, throwing away the width part (that once showed the phone drawing on desktop). So each phone file holds both the light and the dark drawing and picks one with a CSS media query inside the SVG.

**Animation without JavaScript.** GitHub strips scripts and most CSS from SVGs it shows as images, but SMIL animation (`<animate>`, `<animateMotion>`, `<set>`) still runs. Everything moves with SMIL: the name decoding out of scrambled glyphs, the network drawing itself, and the comets of signal travelling along curved synapses. All slices share one timeline, so they stay in sync.

**A network that means something.** Inputs are real skills (LLMs, RAG, Python, TS/JS, Java, Spring Boot). `feeds_for()` works out which skills each project uses, from its language, description and topics, and every signal path starts at one of those skills. It then hops through the hidden-layer neurons nearest its route and ends at that project's card, which lights up when the signal arrives.

**Light and dark.** Each asset is built twice from one palette (two accent colours, with everything else mixed from them). The README uses `<picture>` with `prefers-color-scheme`, so visitors get the version that matches their GitHub theme. Backgrounds match GitHub's own page colours, so the slices join without seams.

**Small slices.** Every slice used to carry the whole 65 KB drawing and only crop the view. Now `crop()` estimates each element's bounding box and keeps only what can show inside that slice, so a card slice is about 7 to 15 KB. The page downloads about a quarter of what it used to, and the hero appears much sooner after the text.

**Projects that pick themselves.** Each run scores every public repo: how recently it was pushed counts most, then topics, stars and forks, a homepage and a real description. Forks, archived repos, repos without a description and coursework-style names (clones, exercises, solutions) are skipped. The best six become the cards, seated under the skills that feed them, and the README's card links are rewritten to match. To steer it, list repos in `PINNED` (always shown) or `EXCLUDE` (never shown) in the script, or add the topic `featured` or `hide-from-profile` to a repo on GitHub. Hand-written taglines live in `TAGLINES`; any other repo gets one cut from its description.

**Live data.** The footer shows the most recently pushed repo. The stats card (total contributions, current and longest streak, and the last 52 weeks) comes from the GraphQL API using the Action's own token, so there's no slow third-party image service. If either API is unreachable, the last good version stays instead of failing the build.

## Changing things

```bash
python scripts/build_tree.py --offline                                       # rebuild without calling the API
python scripts/build_tree.py --style tree --palette champagne --offline     # try another look
```

- **Projects:** chosen automatically (see above). Edit `PINNED` and `EXCLUDE`, tune `score()` or `NOT_SHOWCASE`, or use the `featured` and `hide-from-profile` topics on GitHub.
- **Look:** `STYLE` is `neural` or `tree`. `PALETTE` is `aurora`, `champagne` or `glacier`. Add a palette with two hex colours per mode.
- **Skills card:** edit `SKILLS`.
