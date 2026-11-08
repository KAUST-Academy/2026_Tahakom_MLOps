#!/usr/bin/env python3
"""
Build the course website from course.toml.

The markup and stylesheet are a faithful replication of the existing KAUST
Academy course sites (ported from 2026_Aramco_Data_Science): same class names,
same structure, byte-identical style.css. The difference is that the pages are
generated from one data file instead of hand-written seven times.

This course's slides and labs are PDFs built from LaTeX (LaTeX/build.sh), so
the site links them like any other file. Two things beyond the template are
kept from 2026_Tahakom_Advanced_Data_Engineering, where this file comes from:

  - each day page shows a timetable worked out from its [[days.schedule]]
    blocks, and schedule.html shows every day;
  - a Markdown lab sheet (Labs/Day_N/*.md), if one is ever added, is rendered
    into a themed page, and a row whose `file` is a folder gets <folder>.zip.

Zero dependencies — Python 3.11+ standard library only. No Ruby, no npm, no
network access at any point, so the site can be rebuilt on a locked-down
laptop in a classroom.

    python3 build.py              # build _site/
    python3 build.py --check      # build, then verify every link resolves
    python3 build.py --offline    # build, then zip a USB-ready bundle
    python3 build.py --serve      # build, then serve on http://localhost:8000

Every path it emits is relative, so the same output tree works served by
GitHub Pages and opened straight off a USB stick.
"""

from __future__ import annotations

import argparse
import html
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python < 3.11
    sys.exit(
        "This needs Python 3.11 or newer (for tomllib).\n"
        f"You are running {sys.version.split()[0]} from {sys.executable}"
    )

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "_site"
DIST = ROOT / "dist"

# Copied verbatim into the built site. They are what makes the bundle work
# with no network: the PDFs travel with the HTML.
CONTENT_DIRS = ("Slides", "Labs", "Extra")

# The labs: their PDFs (Labs/Day_N/, plus the execution guide and the capstone
# at the top of Labs/) are copied like the slides. A Markdown sheet among them
# would also be rendered into a page.
LABS = "Labs"

# Never published, never zipped: editor, OS, Python and marimo leftovers, and the
# image tarballs OFFLINE.md has people save into Labs (gigabytes).
JUNK = (".gitkeep", ".DS_Store", ".ipynb_checkpoints", "__pycache__", "__marimo__", "*.pyc",
        "*.tar", "*.tar.gz")
ignore_junk = shutil.ignore_patterns(*JUNK)

# Untracked files a zipped folder should still carry (none in this course).
KIT_DATASETS: tuple[str, ...] = ()

# The inline script from the original pages. style.css defines .navbar-mobile
# in nine places, so this is load-bearing — it is what opens the mobile menu.
NAV_SCRIPT = """  <script>
    const on = (type, el, listener, all = false) => {
      let selectEl = document.querySelector(el);
      if (selectEl) {
        selectEl.addEventListener(type, listener);
      }
    }

    on('click', '.mobile-nav-toggle', function (e) {
      document.querySelector('#navbar').classList.toggle('navbar-mobile')
      this.classList.toggle('bi-list')
      this.classList.toggle('bi-x')
    })
  </script>"""


def e(text: object) -> str:
    """Escape for HTML. Everything from course.toml goes through this."""
    return html.escape(str(text), quote=True)


def para(text: str) -> str:
    """Collapse a TOML multi-line string into one paragraph."""
    return " ".join(str(text).split())


def url(path: str) -> str:
    """Encode a repo-relative path for href, keeping '/' separators."""
    return quote(path.replace("\\", "/"), safe="/")


def is_junk(path: Path) -> bool:
    return any(path.match(p) or p in path.parts for p in JUNK)


# --------------------------------------------------------------------------
# Chrome — replicated from the original pages
# --------------------------------------------------------------------------

def head(title: str, remixicon: bool, root: str = "", sheet: bool = False, sched: bool = False) -> str:
    """The <head>. Only the home page loads remixicon (only it uses ri-* icons).

    `root` is the relative path back to the site root ("../../" for a lab
    sheet), so a page in a subfolder still finds the assets.
    """
    ri = f'\n  <link href="{root}assets/vendor/remixicon/remixicon.css" rel="stylesheet">' if remixicon else ""
    ls = f'\n  <link href="{root}assets/css/labsheet.css" rel="stylesheet">' if sheet else ""
    ls += f'\n  <link href="{root}assets/css/schedule.css" rel="stylesheet">' if sched else ""
    return f"""<!DOCTYPE html>
<html lang="en">

<head>
  <meta charset="utf-8">
  <meta content="width=device-width, initial-scale=1.0" name="viewport">
  <title>{e(title)}</title>

  <!-- CSS Files -->
  <link href="{root}assets/vendor/bootstrap/css/bootstrap.min.css" rel="stylesheet">
  <link href="{root}assets/vendor/bootstrap-icons/bootstrap-icons.css" rel="stylesheet">{ri}
  <link href="{root}assets/css/style.css" rel="stylesheet">{ls}
</head>

<body>
"""


def header(days: list[dict], current: str, root: str = "") -> str:
    """Home page centres the nav; inner pages push the logo left. As in the original."""
    items = [("index", "Home", "index.html")]
    if any(d.get("schedule") for d in days):
        items += [("schedule", "Schedule", "schedule.html")]
    items += [(d["slug"], d["label"], f'{d["slug"]}.html') for d in days]
    items += [("extra", "Extra", "extra.html")]

    links = "\n".join(
        f'          <li><a{" class=\"active\"" if slug == current else ""} href="{root}{href}">{e(label)}</a></li>'
        for slug, label, href in items
    )

    if current == "index":
        container = '<div class="container d-flex align-items-center justify-content-between">'
        logo_cls, nav_cls = "logo", "navbar"
    else:
        container = '<div class="container d-flex align-items-center">'
        logo_cls, nav_cls = "logo me-auto", "navbar order-last order-lg-0"

    return f"""  <!-- ======= Header ======= -->
  <header id="header" class="fixed-top">
    {container}

      <div class="{logo_cls}">
        <a href="{root}index.html">
          <img src="{root}assets/img/kaust-academy-logo.png" alt="KAUST Academy">
        </a>
      </div>

      <nav id="navbar" class="{nav_cls}">
        <ul>
{links}
        </ul>
        <i class="bi bi-list mobile-nav-toggle"></i>
      </nav>

    </div>
  </header>
"""


def footer(course: dict) -> str:
    repo = course.get("repo", "")
    lic = e(course.get("license", "GPL-3.0"))
    link = (
        f'<a\n            href="https://github.com/{e(repo)}?tab=GPL-3.0-1-ov-file#readme"\n'
        f'            target="_blank" rel="noopener">{lic}</a>'
        if repo else lic
    )
    return f"""  <footer id="footer">
    <div class="container d-md-flex py-4">
      <div class="me-md-auto text-center w-100">
        <div class="copyright">
          &copy; Copyright <strong><span>{e(course.get('provider', 'KAUST Academy'))}</span></strong>. All Rights Reserved
        </div>
        <div class="license" style="font-size: 13px; margin-top: 8px; color: #555;">
          Licensed under {link}.
          {e(course.get('license_note', ''))}
        </div>
      </div>
    </div>
  </footer>
"""


# --------------------------------------------------------------------------
# Resource table — .table-container / .custom-table / .table-btn
# --------------------------------------------------------------------------

def target(r: dict) -> tuple[str, str, bool]:
    """(href, button label, download?) for a ready resource with a `file`.

    A Markdown file links to the page built from it, and a folder links to the
    zip built from it.
    """
    f = r["file"]
    if (ROOT / f).is_dir():
        return f"{f.rstrip('/')}.zip", "Download", True
    if f.lower().endswith(".md"):
        return f[:-3] + ".html", "Lab sheet" if r.get("kind") == "lab" else "Open", False
    return f, "Open", False


def resource_row(r: dict) -> str:
    name = e(r.get("name", "Untitled"))
    detail = e(r.get("detail", ""))
    status = r.get("status", "todo")

    if status != "ready":
        action = (
            '<span style="color: #888; font-size: 14px; font-style: italic;">Coming soon</span>'
        )
    else:
        btns = []
        if r.get("file"):
            href, label, dl = target(r)
            btns.append(f'<a href="{url(href)}" class="table-btn"{" download" if dl else ""}>{e(label)}</a>')
        if r.get("colab"):
            # Kept alongside the local file, not instead of it: this course is
            # delivered with no internet, and Colab needs some.
            btns.append(
                f'<a href="{e(r["colab"])}" class="table-btn" target="_blank" rel="noopener">Colab</a>'
            )
        action = " ".join(btns) or '<span style="color: #888;">Coming soon</span>'

    return f"""            <tr>
              <td><strong>{name}</strong></td>
              <td>{detail}</td>
              <td class="text-center">{action}</td>
            </tr>"""


def resource_table(resources: list[dict]) -> str:
    rows = "\n".join(resource_row(r) for r in resources)
    return f"""    <div class="container mb-5 animate-up delay-100">
      <div class="table-container">
        <table class="custom-table">
          <thead>
            <tr>
              <th scope="col" style="width: 25%">Topic</th>
              <th scope="col">Description &amp; Objectives</th>
              <th scope="col" style="width: 20%; text-align: center;">Resource</th>
            </tr>
          </thead>
          <tbody>
{rows}
          </tbody>
        </table>
      </div>
    </div>"""


# --------------------------------------------------------------------------
# Schedule — each day's [[days.schedule]] blocks, laid end to end from the
# day's start. Times are never written by hand: change a block's minutes, or
# move it, and every time after it moves with it.
# --------------------------------------------------------------------------

# Lab IDs: the required labs (C01.1 ... C10.2) and the optional extension labs (X1 ... X3).
LAB_ID_RE = re.compile(r"^(C\d{2}\.\d|X\d)\b")
REF_RE = re.compile(r"^(C\d{2}\.\d|X\d|Topic \d+|Day \d+ Overview|Course Close)\b")
BREAK_WORDS = ("break", "lunch", "prayer", "coffee")


def clock(text: str) -> int:
    """'09:00' -> minutes after midnight."""
    h, m = str(text).split(":")
    return int(h) * 60 + int(m)


def hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def duration(minutes: int) -> str:
    h, m = divmod(minutes, 60)
    return " ".join(x for x in (f"{h} h" if h else "", f"{m} min" if m else "") if x) or "0 min"


def find_resource(day: dict, item: str) -> dict | None:
    """The day's resource that `item` names: its whole name, or the part before
    the colon ("C02.1", "Topic 3")."""
    for r in day.get("resources", []):
        name = r.get("name", "")
        if name == item or name.startswith((item + ":", item + " ")):
            return r
    return None


def timetable(data: dict, day: dict) -> dict | None:
    """The day's blocks with their times, the minutes per kind, and how far the
    day runs past its planned end. None when the day has no schedule."""
    blocks = day.get("schedule", [])
    if not blocks:
        return None
    cfg = data.get("schedule", {})
    start, ends = clock(cfg.get("starts", "09:00")), clock(cfg.get("ends", "17:00"))
    rows, t = [], start
    totals = {"lecture": 0, "lab": 0, "break": 0, "other": 0}
    for b in blocks:
        item, minutes = b["item"], int(b["minutes"])
        r = find_resource(day, item)
        if b.get("kind"):
            kind = b["kind"]
        elif r:
            kind = "lab" if LAB_ID_RE.match(r.get("name", "")) else "lecture" if r.get("kind") == "slides" else "other"
        else:
            kind = "break" if item.lower().startswith(BREAK_WORDS) else "other"
        rows.append({"start": t, "end": t + minutes, "item": item, "minutes": minutes,
                     "kind": kind, "resource": r, "note": b.get("note", "")})
        totals[kind] = totals.get(kind, 0) + minutes
        t += minutes
    return {"rows": rows, "start": start, "end": t, "ends": ends,
            "over": max(0, t - ends), "totals": totals}


def schedule_section(day: dict, s: dict, heading: str, week_link: bool) -> str:
    rows = []
    for row in s["rows"]:
        r = row["resource"]
        if r is None:
            what = e(row["item"])
        elif r.get("status") == "ready" and r.get("file"):
            href, _, dl = target(r)
            what = f'<a href="{url(href)}"{" download" if dl else ""}>{e(r["name"])}</a>'
        else:
            what = f'{e(r["name"])} <span class="sched-todo">not built yet</span>'
        note = f'<div class="sched-note">{e(row["note"])}</div>' if row["note"] else ""
        late = " sched-late" if row["end"] > s["ends"] else ""
        rows.append(f"""            <tr class="sched-{row['kind']}{late}">
              <td class="sched-time">{hhmm(row['start'])}&ndash;{hhmm(row['end'])}</td>
              <td>{what}{note}</td>
              <td class="sched-len">{duration(row['minutes'])}</td>
            </tr>""")
    tot = s["totals"]
    summary = (f"{hhmm(s['start'])} to {hhmm(s['end'])} &middot; lectures {duration(tot['lecture'])}"
               f" &middot; labs {duration(tot['lab'])} &middot; breaks {duration(tot['break'])}")
    if tot.get("other"):
        summary += f" &middot; other {duration(tot['other'])}"
    warning = (
        f'      <p class="sched-warning"><strong>Draft:</strong> this day ends at {hhmm(s["end"])}, '
        f'{duration(s["over"])} after the planned {hhmm(s["ends"])} finish.</p>\n'
        if s["over"] else ""
    )
    note = f'      <p class="sched-daynote">{e(para(day["schedule_note"]))}</p>\n' if day.get("schedule_note") else ""
    more = '      <p class="sched-more"><a href="schedule.html">The whole course schedule</a></p>\n' if week_link else ""
    body = "\n".join(rows)
    return f"""    <div class="container mb-5 animate-up sched" id="{e(day['slug'])}-schedule">
      <h3 class="sched-heading">{heading}</h3>
      <p class="sched-summary">{summary}</p>
{warning}{note}      <div class="table-container">
        <table class="custom-table sched-table">
          <thead>
            <tr>
              <th scope="col" style="width: 22%">Time</th>
              <th scope="col">Block</th>
              <th scope="col" style="width: 16%; text-align: center;">Length</th>
            </tr>
          </thead>
          <tbody>
{body}
          </tbody>
        </table>
      </div>
{more}    </div>
"""


# --------------------------------------------------------------------------
# Markdown — the subset the lab sheets use, rendered with the stdlib only:
# headings, paragraphs, fenced code, pipe tables, lists, blockquotes, rules,
# and inline code, bold, italics, links and bare URLs. Everything is escaped;
# raw HTML in a sheet is shown as text, never passed through.
# --------------------------------------------------------------------------

FENCE_RE = re.compile(r"^(\s*)(`{3,}|~{3,})\s*([\w+-]*)\s*$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
HR_RE = re.compile(r"^\s{0,3}([-*_])(\s*\1){2,}\s*$")
LIST_RE = re.compile(r"^(\s*)([-*+]|\d{1,3}[.)])\s+(.*)$")
TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")
# No * in a URL: **http://localhost:8888** is a bold URL, not a URL ending in **.
URL_RE = re.compile(r"""\bhttps?://[^\s<>()\[\]`|"'*]+[^\s<>()\[\]`|"'.,;:!?*]""")


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "section"


def md_inline(text: str) -> str:
    """Inline Markdown to HTML. Code spans and links are set aside first so
    nothing inside them is formatted twice."""
    stash: list[str] = []

    def keep(fragment: str) -> str:
        stash.append(fragment)
        return f"\x00{len(stash) - 1}\x00"

    # re.S throughout: a paragraph keeps its line breaks, and a span that wraps onto
    # the next source line is still one span.
    def emphasis(s: str) -> str:
        s = e(s)
        s = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"<strong>\1</strong>", s, flags=re.S)
        s = re.sub(r"(?<![\w*])\*(?=\S)(.+?)(?<=\S)\*(?![\w*])", r"<em>\1</em>", s, flags=re.S)
        s = re.sub(r"(?<![\w_])_(?=\S)(.+?)(?<=\S)_(?![\w_])", r"<em>\1</em>", s, flags=re.S)
        return s

    def link(m: re.Match) -> str:
        href = m.group(2)
        ext = ' target="_blank" rel="noopener"' if re.match(r"https?://", href) else ""
        return keep(f'<a href="{e(sheet_href(href))}"{ext}>{emphasis(m.group(1))}</a>')

    text = re.sub(r"(`+)(.+?)\1", lambda m: keep(f"<code>{e(m.group(2).replace(chr(10), ' ').strip())}</code>"),
                  text, flags=re.S)
    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, text)
    text = URL_RE.sub(lambda m: keep(f'<a href="{e(m.group(0))}" target="_blank" rel="noopener">{e(m.group(0))}</a>'), text)
    text = emphasis(text)
    while "\x00" in text:
        text = re.sub(r"\x00(\d+)\x00", lambda m: stash[int(m.group(1))], text)
    return text


def sheet_href(href: str) -> str:
    """A link to another sheet points at the page built from it."""
    if re.match(r"[a-z]+:", href) or href.startswith("#"):
        return href
    path, _, frag = href.partition("#")
    if path.lower().endswith(".md"):
        path = path[:-3] + ".html"
    return path + (f"#{frag}" if frag else "")


def split_row(line: str) -> list[str]:
    """Cells of a pipe-table row; a pipe inside a code span is not a separator."""
    cells, cur, in_code = [], "", False
    s = line.strip()
    s = s[1:] if s.startswith("|") else s
    s = s[:-1] if s.endswith("|") and not s.endswith("\\|") else s
    for ch in s:
        if ch == "`":
            in_code = not in_code
        if ch == "|" and not in_code and not cur.endswith("\\"):
            cells.append(cur)
            cur = ""
        else:
            cur += ch
    cells.append(cur)
    return [c.strip().replace("\\|", "|") for c in cells]


def is_table(lines: list[str], i: int) -> bool:
    return lines[i].lstrip().startswith("|") and i + 1 < len(lines) and bool(TABLE_SEP_RE.match(lines[i + 1]))


def starts_block(lines: list[str], i: int) -> bool:
    line = lines[i]
    return bool(
        FENCE_RE.match(line) or HEADING_RE.match(line) or HR_RE.match(line)
        or line.lstrip().startswith(">") or LIST_RE.match(line) or is_table(lines, i)
    )


def indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def md_blocks(text: str) -> str:
    lines = text.expandtabs(4).split("\n")
    out: list[str] = []
    i, n = 0, len(lines)
    while i < n:
        line = lines[i]
        if not line.strip():
            i += 1
            continue

        m = FENCE_RE.match(line)
        if m:
            pad, fence, lang = m.groups()
            body = []
            i += 1
            while i < n and not re.match(rf"^\s*{re.escape(fence[0])}{{{len(fence)},}}\s*$", lines[i]):
                body.append(lines[i][len(pad):] if lines[i].startswith(pad) else lines[i].lstrip())
                i += 1
            i += 1  # the closing fence
            cls = f' class="language-{e(lang)}"' if lang else ""
            out.append(f"<pre><code{cls}>{e(chr(10).join(body))}</code></pre>")
            continue

        m = HEADING_RE.match(line)
        if m:
            level, title = len(m.group(1)), m.group(2)
            out.append(f'<h{level} id="{slugify(re.sub(r"[`*_]", "", title))}">{md_inline(title)}</h{level}>')
            i += 1
            continue

        if HR_RE.match(line):
            out.append("<hr>")
            i += 1
            continue

        if is_table(lines, i):
            head_cells = split_row(line)
            aligns = []
            for c in split_row(lines[i + 1]):
                left, right = c.startswith(":"), c.endswith(":")
                aligns.append("center" if left and right else "right" if right else "left" if left else "")
            i += 2
            rows = []
            while i < n and lines[i].lstrip().startswith("|"):
                rows.append(split_row(lines[i]))
                i += 1

            def cell(tag: str, text: str, k: int) -> str:
                a = aligns[k] if k < len(aligns) and aligns[k] else ""
                style = f' style="text-align: {a}"' if a else ""
                return f"<{tag}{style}>{md_inline(text)}</{tag}>"

            thead = "".join(cell("th", c, k) for k, c in enumerate(head_cells))
            tbody = "\n".join(
                "<tr>" + "".join(cell("td", r[k] if k < len(r) else "", k) for k in range(len(head_cells))) + "</tr>"
                for r in rows
            )
            out.append(f'<div class="table-wrap"><table>\n<thead><tr>{thead}</tr></thead>\n<tbody>\n{tbody}\n</tbody>\n</table></div>')
            continue

        if line.lstrip().startswith(">"):
            quoted = []
            while i < n and lines[i].lstrip().startswith(">"):
                quoted.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            out.append(f"<blockquote>\n{md_blocks(chr(10).join(quoted))}\n</blockquote>")
            continue

        m = LIST_RE.match(line)
        if m:
            ordered = m.group(2)[0].isdigit()
            base = indent(line)
            items: list[list[str]] = []
            while i < n:
                m = LIST_RE.match(lines[i])
                if not m or m.group(2)[0].isdigit() != ordered or indent(lines[i]) != base:
                    break
                width = len(m.group(1)) + len(m.group(2)) + 1
                item = [m.group(3)]
                i += 1
                while i < n:
                    cur = lines[i]
                    if not cur.strip():
                        j = i
                        while j < n and not lines[j].strip():
                            j += 1
                        if j < n and indent(lines[j]) > base and not (LIST_RE.match(lines[j]) and indent(lines[j]) == base):
                            item.extend([""] * (j - i))
                            i = j
                            continue
                        break
                    if indent(cur) <= base and (LIST_RE.match(cur) or starts_block(lines, i)):
                        break
                    item.append(cur[min(indent(cur), width):])
                    i += 1
                items.append(item)
                j = i
                while j < n and not lines[j].strip():
                    j += 1
                nxt = LIST_RE.match(lines[j]) if j < n else None
                if nxt and nxt.group(2)[0].isdigit() == ordered and indent(lines[j]) == base:
                    i = j
                else:
                    break

            def render_item(item: list[str]) -> str:
                body = "\n".join(item)
                if "" in item or any(FENCE_RE.match(x) or LIST_RE.match(x) for x in item[1:]):
                    return md_blocks(body)
                return md_inline(" ".join(x.strip() for x in item))

            tag = "ol" if ordered else "ul"
            start = int(re.match(r"\d+", LIST_RE.match(line).group(2)).group()) if ordered else 1
            attr = f' start="{start}"' if ordered and start != 1 else ""
            lis = "\n".join(f"<li>{render_item(it)}</li>" for it in items)
            out.append(f"<{tag}{attr}>\n{lis}\n</{tag}>")
            continue

        para_lines = [line]
        i += 1
        while i < n and lines[i].strip() and not starts_block(lines, i):
            para_lines.append(lines[i])
            i += 1
        out.append(f"<p>{md_inline(chr(10).join(x.strip() for x in para_lines))}</p>")

    return "\n".join(out)


def md_page(text: str) -> tuple[str, str]:
    """(title, body HTML). The first H1 becomes the page title and is not
    repeated in the body."""
    m = re.search(r"^#\s+(.+?)\s*$", text, flags=re.M)
    if not m:
        return "", md_blocks(text)
    title = re.sub(r"[`*_]", "", m.group(1))
    return title, md_blocks(text[: m.start()] + text[m.end():])


# --------------------------------------------------------------------------
# Pages
# --------------------------------------------------------------------------

DELAYS = ["delay-100", "delay-200", "delay-300"]


def render_index(course: dict, days: list[dict]) -> str:
    confetti = "\n".join(
        f'      <div class="confetti-shape confetti-{i}"></div>' for i in range(1, 13)
    )
    cards = "\n\n".join(
        f"""          <div class="col-lg-4 col-md-6 d-flex align-items-stretch mb-4 animate-up {DELAYS[i % 3]}">
            <div class="icon-box w-100">
              <i class="{e(d.get('icon', 'ri-function-line'))}"></i>
              <h3><a href="{d['slug']}.html">{e(d['label'])}: {e(d['title'])}</a></h3>
              <p>{e(para(d.get('blurb', '')))}</p>
            </div>
          </div>"""
        for i, d in enumerate(days)
    )

    return f"""{head(course.get('title', 'Course'), remixicon=True)}
{header(days, 'index')}
  <!-- ======= Hero Section ======= -->
  <section id="hero">
    <!-- Confetti shapes -->
    <div class="hero-confetti">
{confetti}
    </div>
    <div class="container text-center animate-up">
      <h1><span>{e(course.get('title_lead', ''))}</span> <br>{e(course.get('title_rest', ''))}</h1>
      <h2 class="animate-up delay-100">{e(para(course.get('tagline', '')))}</h2>
    </div>
  </section>

  <main id="main">

    <section id="features" class="features" style="padding: 60px 0;">
      <div class="container">

        <div class="section-title text-center mb-5 animate-up">
          <p style="color: var(--primary-red); font-weight: bold; letter-spacing: 1px;">COURSE SCHEDULE</p>
          <h3>Daily Breakdown</h3>
        </div>

        <div class="row">
{cards}

        </div>
      </div>
    </section>

  </main>

{footer(course)}
{NAV_SCRIPT}

</body>

</html>
"""


def render_day(course: dict, days: list[dict], day: dict, data: dict) -> str:
    title = f"{day['label']} - {day['title']}"
    s = timetable(data, day)
    sched = schedule_section(day, s, "Schedule", week_link=True) if s else ""
    return f"""{head(title, remixicon=False, sched=bool(s))}
{header(days, day['slug'])}
  <main id="main">
    <div class="breadcrumbs animate-up">
      <div class="container">
        <h2>{e(day['label'])}: {e(day['title'])}</h2>
        <p>{e(para(day.get('blurb', '')))}</p>
      </div>
    </div>

{sched}{resource_table(day.get('resources', []))}
  </main>

{NAV_SCRIPT}

</body>

</html>
"""


def render_extra(course: dict, days: list[dict], extra: list[dict]) -> str:
    return f"""{head('Extra - Additional Resources', remixicon=False)}
{header(days, 'extra')}
  <main id="main">
    <div class="breadcrumbs animate-up">
      <div class="container">
        <h2>Extra Resources</h2>
        <p>Additional materials and references shared during the course.</p>
      </div>
    </div>

{resource_table(extra)}
  </main>

{NAV_SCRIPT}

</body>

</html>
"""


def render_schedule(course: dict, days: list[dict], data: dict) -> str:
    """Every day's timetable on one page, under a table of how each day ends."""
    cfg = data.get("schedule", {})
    overview, sections = [], []
    for d in days:
        s = timetable(data, d)
        if not s:
            continue
        tot = s["totals"]
        over = (f'<span class="sched-over">{duration(s["over"])} over</span>' if s["over"]
                else '<span class="sched-ok">on time</span>')
        overview.append(f"""            <tr>
              <td><a href="#{e(d['slug'])}-schedule">{e(d['label'])}</a></td>
              <td>{e(d['title'])}</td>
              <td class="text-center">{duration(tot['lecture'])}</td>
              <td class="text-center">{duration(tot['lab'])}</td>
              <td class="text-center">{hhmm(s['end'])}</td>
              <td class="text-center">{over}</td>
            </tr>""")
        sections.append(schedule_section(
            d, s, f'<a href="{e(d["slug"])}.html">{e(d["label"])}: {e(d["title"])}</a>', week_link=False))
    rows = "\n".join(overview)
    intro = (f"Every day starts at {hhmm(clock(cfg.get('starts', '09:00')))} and is planned to finish by "
             f"{hhmm(clock(cfg.get('ends', '17:00')))}. The times follow from the length of each block.")
    note = f'      <p class="sched-daynote">{e(para(cfg["note"]))}</p>\n' if cfg.get("note") else ""
    return f"""{head('Schedule - ' + course.get('title', 'Course'), remixicon=False, sched=True)}
{header(days, 'schedule')}
  <main id="main">
    <div class="breadcrumbs animate-up">
      <div class="container">
        <h2>Daily Schedule</h2>
        <p>{e(intro)}</p>
      </div>
    </div>

    <div class="container mb-5 animate-up sched">
      <h3 class="sched-heading">The course at a glance</h3>
{note}      <div class="table-container">
        <table class="custom-table sched-table">
          <thead>
            <tr>
              <th scope="col">Day</th>
              <th scope="col">Topic</th>
              <th scope="col" style="text-align: center;">Lectures</th>
              <th scope="col" style="text-align: center;">Labs</th>
              <th scope="col" style="text-align: center;">Ends</th>
              <th scope="col" style="text-align: center;">Against plan</th>
            </tr>
          </thead>
          <tbody>
{rows}
          </tbody>
        </table>
      </div>
    </div>

{"".join(sections)}  </main>

{NAV_SCRIPT}

</body>

</html>
"""


def render_sheet(days: list[dict], rel: str, text: str, owner: dict | None) -> str:
    """A lab sheet: the day page's chrome around the rendered Markdown.

    `owner` is the day (or the Extra page) that lists the sheet; its tab is
    highlighted and the back link returns to it.
    """
    root = "../" * rel.count("/")
    title, body = md_page(text)
    title = title or Path(rel).stem.replace("_", " ")
    slug = owner["slug"] if owner else ""
    back = (
        f'      <p class="sheet-back"><a href="{root}{slug}.html">&larr; {e(owner["label"])}</a></p>\n'
        if owner else ""
    )
    where = f"{owner['label']} · " if owner and owner["slug"] != "extra" else ""
    return f"""{head(title, remixicon=False, root=root, sheet=True)}
{header(days, slug, root)}
  <main id="main">
    <div class="breadcrumbs">
      <div class="container">
        <h2>{e(title)}</h2>
        <p>{e(where)}Lab sheet</p>
      </div>
    </div>

    <div class="container mb-5">
{back}      <article class="lab-sheet">
{body}
      </article>
    </div>
  </main>

{NAV_SCRIPT}

</body>

</html>
"""


# --------------------------------------------------------------------------
# Build
# --------------------------------------------------------------------------

def load() -> dict:
    with open(ROOT / "course.toml", "rb") as fh:
        return tomllib.load(fh)


def groups(data: dict) -> list[tuple[dict, list[dict]]]:
    """(page, resources) for every page with a resource table."""
    out = [(d, d.get("resources", [])) for d in data.get("days", [])]
    out.append(({"slug": "extra", "label": "Extra"}, data.get("extra", [])))
    return out


def sheets() -> list[Path]:
    """The published lab sheets: Labs/README.md and every .md under Labs/Day_N/."""
    labs = ROOT / LABS
    found = [labs / "README.md"] if (labs / "README.md").exists() else []
    found += sorted(p for p in labs.glob("Day_*/**/*.md") if not is_junk(p))
    return found


def zip_files(src: Path) -> list[Path]:
    """The files a folder's zip carries. In a git checkout: what git tracks, with the
    .gitkeep that keeps a folder in existence after unzipping, plus the downloaded
    datasets; never what the labs wrote while they ran on this machine (events,
    benchmarks, replays, PDFs), which would reach every participant as theirs.
    Outside a checkout: every file but the junk."""
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=src,
                             capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return sorted(p for p in src.rglob("*") if p.is_file() and not is_junk(p.relative_to(src)))
    tracked = {src / f for f in out.decode().split("\0") if f}
    datasets = {p for pattern in KIT_DATASETS for p in src.glob(pattern)}
    return sorted(p for p in tracked | datasets if p.is_file()
                  and (p.name == ".gitkeep" or not is_junk(p.relative_to(src))))


def zip_dir(src: Path, target: Path) -> None:
    """Zip a folder under its own name, keeping file modes (fetch.sh stays executable)."""
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for p in zip_files(src):
            z.write(p, Path(src.name) / p.relative_to(src))


def build() -> dict:
    data = load()
    course = data.get("course", {})
    days = data.get("days", [])
    extra = data.get("extra", [])

    if SITE.exists():
        shutil.rmtree(SITE)
    SITE.mkdir(parents=True)

    # theme/ -> _site/assets/, preserving the css/ img/ vendor/ layout the
    # markup references.
    shutil.copytree(ROOT / "theme", SITE / "assets", ignore=ignore_junk)

    for name in CONTENT_DIRS:
        src = ROOT / name
        if src.is_dir():
            shutil.copytree(src, SITE / name, ignore=ignore_junk)

    # Lab sheets -> pages. Anything else in a Day_N folder (an image a sheet
    # shows, say) is copied next to its page.
    owners = {r["file"]: page for page, rs in groups(data) for r in rs if r.get("file")}
    for p in sorted((ROOT / LABS).glob("Day_*/**/*")):
        if p.is_file() and not is_junk(p.relative_to(ROOT)) and p.suffix != ".md":
            (SITE / p.relative_to(ROOT)).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, SITE / p.relative_to(ROOT))
    for p in sheets():
        rel = p.relative_to(ROOT).as_posix()
        out = SITE / rel[:-3]
        out = out.with_name(out.name + ".html")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render_sheet(days, rel, p.read_text(encoding="utf-8"), owners.get(rel)), encoding="utf-8")

    # Any folder a resource names (the lab kit) -> <folder>.zip next to the pages.
    for _, rs in groups(data):
        for r in rs:
            f = r.get("file")
            if f and r.get("status") == "ready" and (ROOT / f).is_dir():
                zip_dir(ROOT / f, SITE / f"{f.rstrip('/')}.zip")

    (SITE / "index.html").write_text(render_index(course, days), encoding="utf-8")
    for d in days:
        (SITE / f"{d['slug']}.html").write_text(render_day(course, days, d, data), encoding="utf-8")
    (SITE / "extra.html").write_text(render_extra(course, days, extra), encoding="utf-8")
    scheduled = [(d, timetable(data, d)) for d in days if d.get("schedule")]
    if scheduled:
        (SITE / "schedule.html").write_text(render_schedule(course, days, data), encoding="utf-8")
    (SITE / ".nojekyll").write_text("", encoding="utf-8")

    pages = 2 + len(days) + (1 if scheduled else 0)
    n = len(sheets())
    print(f"built {pages} pages{f' and {n} lab sheets' if n else ''} -> {SITE.relative_to(ROOT)}/")
    for d, s in scheduled:
        if s["over"]:
            print(f"  schedule: {d['label']} ends {hhmm(s['end'])}, "
                  f"{duration(s['over'])} after {hhmm(s['ends'])}")
    return data


HREF_RE = re.compile(r'(?:href|src)="([^"]+)"')


def check(data: dict) -> int:
    """Verify every ready resource points at a file that exists, and every
    relative link in the built site resolves."""
    problems: list[str] = []
    todo = ready = 0

    for page, resources in groups(data):
        for r in resources:
            name = r.get("name", "?")
            if r.get("status", "todo") != "ready":
                todo += 1
                continue
            ready += 1
            f = r.get("file")
            if not f:
                problems.append(f"{page['label']}: '{name}' is ready but has no `file`")
            elif not (ROOT / f).exists():
                problems.append(f"{page['label']}: '{name}' -> missing file {f}")

    # A schedule block that names a lab or session the day does not list is a
    # typo, not a break: it would show as plain text and never link.
    for d in data.get("days", []):
        for b in d.get("schedule", []):
            if REF_RE.match(b.get("item", "")) and not find_resource(d, b["item"]):
                problems.append(f"{d['label']} schedule: '{b['item']}' matches no resource on that day")

    # Every relative href/src on every built page, lab sheets included.
    for page in sorted(SITE.rglob("*.html")):
        for href in HREF_RE.findall(page.read_text(encoding="utf-8")):
            parts = urlsplit(html.unescape(href))
            if parts.scheme or parts.netloc or not parts.path:
                continue
            if not (page.parent / unquote(parts.path)).resolve().exists():
                problems.append(f"{page.relative_to(SITE).as_posix()}: link to missing {parts.path}")

    linked = {r["file"] for _, rs in groups(data) for r in rs if r.get("file")}
    # as_posix(): course.toml paths use '/', and on Windows str() would give '\'.
    material = [p for p in sorted((ROOT / "Slides").rglob("*")) if p.is_file()]
    material += [p for p in sorted((ROOT / "Extra").rglob("*")) if p.is_file()]
    material += [p for p in sorted((ROOT / LABS).rglob("*.pdf")) if p.is_file()]
    material += sheets()
    orphans = [
        p.relative_to(ROOT).as_posix()
        for p in material
        if not is_junk(p.relative_to(ROOT)) and p.relative_to(ROOT).as_posix() not in linked
    ]

    print(f"\nlinks: {ready} ready, {todo} coming soon")
    for o in orphans:
        print(f"  orphan (in repo, not on any page): {o}")
    for p in problems:
        print(f"  BROKEN: {p}")

    if problems:
        print(f"\n{len(problems)} broken link(s).")
        return 1
    print("all links resolve.")
    return 0


def offline(data: dict) -> None:
    DIST.mkdir(exist_ok=True)
    course = data.get("course", {})
    stem = course.get("title", "course").replace(" ", "_").replace("(", "").replace(")", "")
    target = DIST / f"{stem}_offline.zip"
    extras = [p for p in (ROOT / "OFFLINE.md", ROOT / "requirements.txt") if p.exists()]

    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(SITE.rglob("*")):
            if p.is_file():
                z.write(p, Path(stem) / p.relative_to(SITE))
        for p in extras:
            z.write(p, Path(stem) / p.name)

    print(f"\noffline bundle -> {target.relative_to(ROOT)} ({target.stat().st_size / 1_048_576:.1f} MB)")
    print("  unzip it, open index.html — no server and no internet needed.")


def serve() -> None:
    import http.server
    import socketserver

    handler = lambda *a, **k: http.server.SimpleHTTPRequestHandler(  # noqa: E731
        *a, directory=str(SITE), **k
    )
    with socketserver.TCPServer(("", 8000), handler) as httpd:
        print("serving _site/ at http://localhost:8000  (ctrl-c to stop)")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print()


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--check", action="store_true", help="verify every link resolves")
    ap.add_argument("--offline", action="store_true", help="zip a USB-ready bundle")
    ap.add_argument("--serve", action="store_true", help="preview on localhost:8000")
    args = ap.parse_args()

    data = build()
    rc = check(data) if (args.check or args.offline) else 0
    if args.offline and rc == 0:
        offline(data)
    if args.serve and rc == 0:
        serve()
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
