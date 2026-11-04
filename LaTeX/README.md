# Slide and lab sources

Every PDF the site links is built from this folder: the teaching slides in
`Slides/`, the labs in `Labs/`, and the two complete decks in `Extra/`. Change a
slide or a lab by editing its source here and rebuilding, never by editing a PDF.

```bash
LaTeX/build.sh                                                    # every deck, in parallel (about 6 minutes)
LaTeX/build.sh slides/Day_2/03_Batch_and_Streaming_Data_Ingestion.tex   # one deck (path relative to LaTeX/)
LaTeX/build.sh labs/Day_5/*.tex                                   # several
LaTeX/build.sh -j 4 ...                                           # at most 4 at once
LaTeX/build.sh --keep-logs ...                                    # keep LaTeX/build/ for debugging
```

A deck is copied out only when it built cleanly. A failing deck keeps its log in
`LaTeX/build/logs/`, and the script exits non-zero. For each deck that builds it
prints the page count and any overfull boxes, missing characters or undefined
references; on the current sources all three are zero for every deck. After a
rebuild, run `python3 build.py --check` from the repository root.

---

## Toolchain

XeLaTeX, because the theme loads its fonts with `fontspec`; the sources refuse any
other engine. The TinyTeX used by the other Tahakom courses builds these decks once
it has the packages they add:

```bash
curl -sL https://yihui.org/tinytex/install-bin-unix.sh | sh      # a fresh Mac only
tlmgr update --self
tlmgr install xetex fontspec beamer translator pgf amscls adjustbox collectbox \
  fix-cm fontawesome5 pgfplots tcolorbox tikzfill pdfcol listingsutf8 enumitem \
  colortbl booktabs environ trimspaces
```

`build.sh` uses `xelatex` from `PATH`, or finds it in `~/Library/TinyTeX`,
`~/.TinyTeX` or `/Library/TeX/texbin`. On Windows, run it from Git Bash with MiKTeX
or TeX Live installed. The fonts (Liberation Sans and DejaVu Sans Mono, under their
own licences in `fonts/`) travel with the sources, so what is installed on the
machine does not change the output.

Every deck is built twice: the slides place overlays against the page corner and
point at pages by reference, which only the second pass knows.

---

## Layout

Two LaTeX projects, as they were received. They share a theme but not every file
of it (`common/` differs between them), so each keeps its own.

```
LaTeX/
├── build.sh
├── slides/                       # the teaching deck, v63
│   ├── main.tex                  #   the source's whole-course build: title, roadmap, days 1-10, thank you
│   ├── preamble.tex  course-navigation.tex  component-profiles.tex
│   ├── days/dayNN.tex            #   the source's per-day lists of topic files
│   ├── lessons/teaching/dayNN/   #   one file per topic: NN-dDD-tTT.tex (00-overview is the day's opening)
│   ├── lessons/day-maps/         #   each day's architecture map
│   ├── common/  figures/  fonts/ #   theme packages, TikZ figures and logos, fonts
│   ├── Day_N/NN_<Topic>.tex      #   DECK FILES: one per PDF in Slides/Day_N/
│   └── Extra/MLOps_Teaching_Deck.tex
└── labs/                         # the labs and capstone deck, v62
    ├── main.tex                  #   the source's build: execution guide, labs appendix, capstone
    ├── LAB_INDEX.csv             #   the twenty labs and the files of each
    ├── appendices/execution-guide.tex, appendices/execution/   # the Hands-On Execution Guide
    ├── appendices/labs/dayNN/    #   lab instructions and worksheets
    ├── capstone/                 #   the enterprise capstone; C10.2 is presented here
    ├── extensions/               #   optional labs and capstone extras: kept, not built (see below)
    ├── common/  figures/  fonts/
    ├── Day_N/CNN.K_<Title>.tex   #   DECK FILES: one per lab, into Labs/Day_N/
    ├── Guide/                    #   the execution guide and the capstone, into Labs/
    └── Extra/MLOps_Labs_and_Capstone.tex
```

### Deck files

A deck file is the source's document class and preamble, then the inputs of one PDF.
A topic deck:

```latex
\input{preamble.tex}
\hypersetup{pdftitle={Machine Learning Operations - Day 2, Topic 3: Batch and Streaming Data Ingestion}}
\begin{document}
\daynumber{2}\daytitle{Production ML Pipelines}       % as days/day02.tex sets them
\section{Day 2: Production ML Pipelines}
\title{Production ML Pipelines}
\subtitle{Machine Learning Operations}
\input{lessons/teaching/day02/03-d02-t02.tex}
\end{document}
```

Every frame sets its own footer through `\mlopsFrameContext` and
`course-navigation.tex`, so a topic builds the same alone as inside the whole deck.
To change what a PDF holds, edit its deck file; to change a slide, edit the topic
file it inputs. The topic files are numbered in the deck's teaching order, while
their `tNN` names keep the topic numbers of the course proposal, which is why
`03-d02-t02.tex` is Day 2's third topic.

Each day's **overview deck** (`00_Day_Overview`) is the day cover, the day map and
the day's opening slides. Day 1's also opens the course with the title slide and
the roadmap; in that deck the roadmap's links to the other days' covers are plain
text, since those covers are in other PDFs. Day 10's last topic, Production
Readiness Criteria, closes with the thank-you slide.

Each **lab deck** is the day's labs cover, then the lab's brief, instructions and
worksheets, exactly as `appendices/labs/dayNN.tex` lists them. A day's second lab
ends with that day's evidence handoff from Section 3 of the execution guide. The
appendix's "Lab index" link is dropped in a single-lab PDF, which has no index to
link to; "Lab brief" stays. C10.2 is built as the source presents it, under the
capstone cover in the capstone section.

`Guide/Hands_On_Execution_Guide.tex` is `appendices/execution-guide.tex` without the
labs appendix and the capstone, which have PDFs of their own.
`Guide/Enterprise_MLOps_Capstone.tex` is the capstone section, `capstone/section.tex`.
The two `Extra/` deck files input the projects' own `main.tex`, so the complete
decks are exactly what the sources build.

### Speaker notes

The slides carry speaker notes as `\note{...}`, hidden by the preamble's
`\setbeameroption{hide notes}`. To print a notes version of a deck, change that to
`show notes on second screen=right` (or `show only notes`) and build it; it is not
published.

---

## Provenance

Two archives, received on 2 November 2026 and kept, git-ignored, at the root of
the repository:

- **`MLOps_slides.zip`**: the LaTeX of the teaching deck, *Machine Learning
  Operations - Classroom Slides v63*. Unchanged in `slides/`.
- **`MLOps_Labs_and_Capstone.zip`**: the LaTeX of *MLOps Labs and Capstone v62*,
  with its PDF. Unchanged in `labs/`, except:
  - its `fonts/` held only the licences, so the Liberation Sans and DejaVu Sans Mono
    files are copied from the slides archive, which has the same fonts;
  - the v62 PDF is not kept: `Extra/MLOps_Labs_and_Capstone.pdf` is rebuilt from the
    sources, and it matches it, 132 pages against 132, 982,544 bytes against 982,552.

Added here: `build.sh` and the deck files in `slides/Day_N/`, `slides/Extra/`,
`labs/Day_N/`, `labs/Guide/` and `labs/Extra/`.

Not built: `labs/extensions/`, the optional labs per day and capstone extras. The
source keeps them as "preserved optional content; not referenced by main.tex", and
the v62 PDF does not contain them. Those that became required worksheets were moved
into `appendices/labs/` by the source itself.
