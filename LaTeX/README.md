# Slide and lab sources

Every PDF the site links is built from this folder: the teaching slides in
`Slides/`, the labs in `Labs/`, and the two complete decks in `Extra/`. Change a
slide or a lab by editing its source here and rebuilding, never by editing a PDF.

```bash
LaTeX/build.sh                                                    # every deck, in parallel (about 8 minutes)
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

Two LaTeX projects, each also an Overleaf project as it stands (`README-OVERLEAF.md`,
`latexmkrc`). They share a theme but not every file of it (`common/` differs
between them), so each keeps its own.

```
LaTeX/
├── build.sh
├── slides/                       # the teaching deck, v6.4
│   ├── main.tex                  #   the source's whole-course build: title, roadmap, days 1-10, thank you
│   ├── main-dayNN.tex            #   the source's one-day builds, for editing on Overleaf
│   ├── preamble.tex  course-navigation.tex  component-profiles.tex
│   ├── days/dayNN.tex            #   the source's per-day lists of topic files
│   ├── lessons/teaching/dayNN/   #   one file per topic: NN-dDD-tTT.tex (00-overview is the day's opening,
│   │                             #   99-recap the day's recap; day10/99-course-close the course close)
│   ├── lessons/day-maps/         #   each day's architecture map
│   ├── common/  figures/  fonts/ #   theme packages, TikZ figures and logos, fonts
│   ├── Day_N/NN_<Topic>.tex      #   DECK FILES: one per PDF in Slides/Day_N/
│   └── Extra/MLOps_Teaching_Deck.tex
└── labs/                         # the labs and capstone deck, v6.4
    ├── main.tex                  #   the source's build: execution guide, labs appendix, capstone
    ├── LAB_INDEX.csv             #   the twenty required labs, their files and code folders
    ├── appendices/execution-guide.tex, appendices/execution/   # the Hands-On Execution Guide
    ├── appendices/labs/dayNN/    #   lab instructions and worksheets (lab-3: the day's extension lab)
    ├── capstone/                 #   the enterprise capstone; C10.2 is presented here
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
text, since those covers are in other PDFs. Each day's recap
(`lessons/teaching/dayNN/99-recap.tex`) closes that day's last topic deck. Day 10
then has a deck of its own, `11_Course_Close`: the course on one page, what to do
next week, and the thank-you slide.

Each **lab deck** is the day's labs cover, then the lab's brief, instructions and
worksheets, exactly as `appendices/labs/dayNN.tex` lists them. A day's second lab
ends with that day's evidence handoff from Section 3 of the execution guide. The
extension labs X1 to X3 are built the same way, under their day's labs cover. The
appendix's "Lab index" link is dropped in a single-lab PDF, which has no index to
link to; "Lab brief" stays. C10.2 is built as the source presents it, under the
capstone cover in the capstone section.

`Guide/Hands_On_Execution_Guide.tex` is `appendices/execution-guide.tex` without the
labs appendix and the capstone, which have PDFs of their own.
`Guide/Enterprise_MLOps_Capstone.tex` is the capstone section, `capstone/section.tex`.
The two `Extra/` deck files input the projects' own `main.tex`, so the complete
decks are exactly what the sources build.

### Speaker notes

v6.4 is the source's *student edition*: it has no speaker notes. The instructor
notes and reference answers the lab guide mentions are not in this repository.

### Optional slides

A slide that is reading material, skipped in class when the day runs short, has
the frame option `optional`:

```latex
\begin{frame}[label=v30-intro-containerd,optional]{containerd Container Runtime}
```

It shows an **Optional** tag in the footer, next to the slide number; nothing on
the slide moves. The option and the tag are defined in `slides/common/`
(`beamerthememlops.sty` and `mlops-navigation.sty`). 107 of the 774 slides are
optional, chosen so that each day's lecture fits about 135 minutes of the
09:00-16:00 day: tool tours where a comparison slide already makes the choice,
hardware detail no lab uses, material another day or an extension lab repeats,
and second "In Code" slides. `course.toml`'s topic minutes count only the slides
that are not optional (two minutes each, rounded up to five per topic), so after
marking or unmarking a slide, update that topic's minutes there.

---

## Provenance

**Version 2.1**, pushed by the course author on 8 November 2026 as two Overleaf
projects (`MLOps_Slides_v2.1`, `MLOps_Labs_and_Capstone_v2.1`), the lab code
(`mlops-labs`) and the two complete PDFs. They are here as `slides/`, `labs/` and
`../Code/`; the complete PDFs are rebuilt into `Extra/` instead of kept. Changed
here, beyond adding the deck files:

- `days/dayNN.tex` inlined each day's recap (and on Day 10 the course close); they
  are back in their own files, `lessons/teaching/dayNN/99-recap.tex` and
  `day10/99-course-close.tex`, which `days/dayNN.tex` inputs, so `main.tex` builds
  the same deck and the topic decks can include them.
- Slide text: internal references removed from twelve slide sources ("per the
  Day 2 research brief", "chapter day05 §…", "original Day 2 frame 40"); the
  capstone handoff names the capstone brief and repository instead of
  `capstone/section.tex`; Prefect's acquisition of Dagster is no longer called a
  merger; the Orca citation gives the paper's figure (36.9× FasterTransformer's
  throughput at the same latency) instead of "8× over static batching"; on Day 3,
  sequence parallelism turns TP's all-reduces into all-gather plus reduce-scatter,
  and DeepSeek-V3's FP8 scaling is per-block, not per-tensor.
- Code on slides: 7 bp on 8 bp instead of 6.3 bp on 7.5 bp, for the projector.
- Optional slides: the `optional` frame option and its footer tag, on 107 slides
  (see above); three more internal references removed from sources ("chapter 7,
  Table …", "chapter 9 …").

Earlier versions (slides v63, labs v62, received 2 November 2026) are in the
history at commit `584693d`.

Added here: `build.sh` and the deck files in `slides/Day_N/`, `slides/Extra/`,
`labs/Day_N/`, `labs/Guide/` and `labs/Extra/`.
