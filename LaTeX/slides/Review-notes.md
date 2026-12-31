# Version 6.4

12 findings on 10 slides. Slides 60, 391, 586 and 657 use darker headings. Slides 235 and 685 use YAML highlighting for embedded expressions. Slide 423 clarifies batch timing in the shared template. Slide 461 shows streaming during generation. Slide 118 distinguishes enqueues from deliveries. Slide 558 checks model responses, preserves retry counts and requires confirmed delivery before committing. See lab-updates/README.md.

# Version 6.3

Five slide-specific revisions and one shared code style change affect 57 distinct teaching slides. The cover and PDF metadata identify the release.

- 49. Place per-Pod admission on the Kueue-managed branch.
- 67. Specify decimal byte rates and explain how to convert bit rates.
- 119. State the single-partition assumption and explain when to commit per-partition offsets.
- 423. Distinguish the batch limit from actual occupancy, and explain timeout and inference interval units.
- 461. Label the decode interval separately and show total time across both phases.

The shared code style uses #00666A for keywords and section headers on #E3EAF2. All code listings, the excerpt index and executable lab files are unchanged.

# Version 6.2

14 review items on 13 slides. The cover and PDF metadata show the new release.

- 97. Stack the DSL decorators and increase the diagram label size.
- 145. Describe DVC metadata without assuming a fixed file size.
- 152. Distinguish a simulated temporary failure from arbitrary runtime errors.
- 248. Explain what the GPU taint and matching toleration control.
- 339. Include the tenant and model permission checks from the lab. Clarify which identifiers can remain in audit logs.
- 403. Distinguish model_digest from calibration_hash.
- 449. Enlarge the service labels and separate the fallback guidance from the routing diagram.
- 464. Identify logical block order and show each sequence's block table.
- 531. Explain how the refund gateway constructs the idempotency key.
- 593. Separate eviction budgets from Deployment rollout controls.
- 694. State the steady traffic assumption and describe request-weighted errors.
- 708. Explain when the analysis can finish and how to check later weights.
- 726. Distinguish the trusted lab header from verified identity and separate human approval from refund caps.

The executable lab files are unchanged. Code-examples.csv identifies the revised excerpt on slide 339.

# Version 6.1

21 review items on 18 slides. The cover and PDF metadata identify the release.

- 97. Separate cache reuse from publication of a new component result.
- 100. Trace dispatch from the scheduler through the configured executor to the worker. Keep runtime API traffic separate.
- 148. Explain infrastructure recovery and distinguish the Airflow lab version.
- 261. Label all three decisions and route rejection through a right-angle connector.
- 385. Increase exponent contrast and separate the bit fields. Show average INT4 and MXFP4 storage including each shared scale (before padding).
- 414. Distinguish a runtime comparison from testing a saved INT8 plan and checking quality against FP32.
- 419. Label classification and metadata rules separately. Leave space between output boxes and definitions.
- 449. Apply input and output checks to fallback calls and stop denied requests.
- 459. Require a nonempty draft. See lab-updates/Code/capstone/services/assist.py for the matching service.
- 517. Explain shared-prefix routing and shorten the diagnostic strip.
- 518. Present token budgets as benchmark starting points.
- 519. Count prefill and supporting costs once.
- 524. Enlarge return labels and move the loop limit into the operations note. Identify the refund operation separately from its caps.
- 575. Show the Prometheus empty-result setting and explain how it differs from zero.
- 587. Place the mirroring label between regional boundaries.
- 626. Use the closing note to explain replica labels.
- 694. Separate threshold crossing from notification timing.
- 703. Route the analysis trigger through a labeled elbow.

# Version 6.0

- 426. Explain how batching can improve Tensor Core utilization.
- 466. Identify the vLLM token budget and qualify the tuning examples. Distinguish active KV cache demand from configured limits.
- 766. Show stored secrets and dynamic credentials as alternative delivery paths in the editable TikZ diagram.

# Version 5.9

Eight review corrections in seven lesson frames. Search for "Teaching diagram" and the slide number to edit the TikZ source.

- 82. Separate Xid descriptions from actions and add clearance.
- 184. Adjust the ASHA example scores at the first two milestones.
- 239. Distinguish Terraform lock acquisition from state access. Explain CLI workspace isolation.
- 305. Separate the pending response, completion report and second poll.
- 426. Show the timer starting at the first frame and expiring at 33 ms.
- 466. Qualify vLLM preemption by scheduling policy.
- 588. Mark the recovery timeline as schematic.

# Version 5.8

Revised 13 editable diagrams for the 25 review findings. Source is in the corresponding lesson frames. Slides 82, 148, 184, 239, 285, 305, 426, 468, 588, 589, 603, 750, 766. Search for "Teaching diagram" in the lesson sources. All times and capacities in illustrative diagrams are examples.

# Version 5.7

Editable diagrams are in the corresponding lesson frames. Slides 48, 82, 83, 125, 148, 184, 239, 285, 305, 345, 426, 466, 468, 588, 589, 603, 639, 659, 750, 766. Search for "Teaching diagram" in the lesson sources. All times and capacities in illustrative diagrams are examples.

# Version 5.6

Slide 11 distinguishes desired and observed state, API requests and watch events, and the roles of controllers, the scheduler and operators. Edit the TikZ diagram in lessons/teaching/day01/01-d01-t01.tex.

# Version 5.5

Slide 106 separates workflow decisions from tool retries and illustrates state reconciliation, execution identity and checkpoint recovery. The editable TikZ source is in lessons/teaching/day02/02-d02-t06.tex.

# Version 5.4

Slide 105 separates DAG scheduling from task deferral and illustrates trigger registration, event delivery, queueing and worker capacity. The editable TikZ source is in lessons/teaching/day02/02-d02-t06.tex.

# Version 5.3

Slide 104 distinguishes CronJob configuration, controller behavior, Job execution limits and overlapping runs. Edit the TikZ diagram in lessons/teaching/day02/02-d02-t06.tex.

# Version 5.2

Slide 13 explains tenant isolation across the Kubernetes API, network and application. Its editable TikZ diagram is in lessons/teaching/day01/01-d01-t01.tex.

# Version 5.1

Slide 12 clarifies ReplicaSet management, Job completion, container scope and durable storage. The diagram is editable in lessons/teaching/day01/01-d01-t01.tex.

# Version 5.0

Standardized diagram captions, panel backgrounds and connectors. Consolidated TikZ styles and removed unused palette arguments. The 788 frames and code examples are preserved.

# Version 4.9

58 findings on 50 slides. Presidio is the sole named example. The routing tiers are illustrative. ETTR boundaries depend on the run. Label coverage is explained without assuming an evaluation curve. Code excerpts are unchanged.

# v4.8 — Terminology

351 recommendations across 234 slides. Definitions are integrated into the text, diagrams and editable courseTerms lines. Recheck baseline positions after any reflow.

# Version 4.7

Updated diagram connections, label placement, card alignment and visual hierarchy on 70 slides. Corrected capacity card text on slide 425 and the PDF title. The deck retains 788 frames.

# Version 4.6

Slide 73 now routes the incident decision arrow halfway between the two rows of cards.

# Version 4.5

Added 1.5 bp below inline numbered headings. The shared setting is in common/mlops-unified-components.sty. Side-by-side comparison cards and process cards share a common height within each row.

# Version 4.4

Balanced the diagram colors and centered numbered badges against the title text.

# Version 4.3

Unified system and pipeline diagrams across the course using the Kubeflow compilation example. All diagrams remain editable. Version 4.2 text and code are unchanged.

# Version 4.2

Updated the timeline on slide 50 and the RDMA and GDS comparison on slide 61. Both diagrams remain editable in the Day 1 topic files. All 788 frames and the existing code examples are retained.

# Version 4.1

Slides 43 and 49 clarify controller responsibilities, runtime references, queue admission, scheduling and disruption policies. The diagrams are editable in lessons/teaching/day01/04-d01-t04.tex. The code examples are unchanged.

# MLOps classroom slides v4.0

Version 4.0 addresses 26 review findings across 22 slides. Diagram sources and code listings remain editable.

The combined, daily and topic entry points share one theme and preamble. Canvas introductions and source notes are defined in common/mlops-canvas.sty. Card and table styles use the shared components directly. The 788-slide sequence is unchanged. The TensorRT 11.x example on slide 414 uses the updated lab script.

## Version 3.5 history

Removed redundant top category labels on 20 slides. The numbered cards, diagram labels and Version 3.4 lab files are unchanged.

## Version 3.4 history

This release covers the 66 review items across 65 slides. The editable figures, source notes, code excerpts and lab updates are included. See lab-updates/README.md for changed lab behavior. Line ranges refer to the original files or to bundled updates. Displayed excerpts may reflow long statements, shorten comments and omit surrounding lines. Run the full files in their lab context.

## Version 3.3 history

Version 3.3 addresses 35 findings across 29 slides. Number badges and their headings now share one line. The lab updates include a preview-specific quality analysis.

## Version 3.2 history

Version 3.2 addresses 78 findings on 74 slides. The index below records the historical Version 3.1 introductions. Refer to each frame for its current wording.

## Version 3.1 history

Version 3.1 applies all 383 approved introductory sentences from the Version 3.0 review. The course retains the November 2026 course date and all 788 slides in their original order.

## Editing the introductions

The index below uses the combined PDF page numbers. Each sentence appears directly in its frame. Search for the sentence or frame label to edit it. The courseIntro and compactIntro commands in preamble.tex format new introductions. Existing diagrams and card layouts use their own lead styles. Where the previous opening served as an example or configuration detail, it remains in the slide body.

Local spacing, line height, and diagram scale adjustments keep introductions clear of the content and sources. Diagrams remain editable in LaTeX. All 90 code blocks are unchanged from Version 3.0. Code-examples.csv identifies the 86 repository excerpts. The full lab files are required to run the examples.

## Build the slides

Compile main.tex with XeLaTeX. Allow latexmk to run all passes so source notes, navigation and diagram positions settle. Use the main-day files for shorter editing builds. See README-OVERLEAF.md for details.

## Introduction index

| Slide | Action | Frame label |
| --- | --- | --- |
| 5 | Added | `v54-day01-architecture` |
| 8 | Revised | `v7-day01-core-007` |
| 12 | Revised | `v7-day01-core-009` |
| 13 | Revised | `v7-day01-core-011` |
| 19 | Added | `v64-code-01-d01-t01` |
| 23 | Added | `v7-day01-restored-015` |
| 26 | Added | `v7-day01-restored-017` |
| 27 | Added | `v7-day01-restored-021` |
| 28 | Added | `v7-day01-restored-023` |
| 29 | Added | `v64-code-02-d01-t02` |
| 31 | Added | `v7-day01-restored-007` |
| 37 | Revised | `v30-intro-yunikorn` |
| 38 | Revised | `v30-intro-kai` |
| 41 | Added | `v64-code-03-d01-t03` |
| 44 | Revised | `v30-intro-kubeflow-trainer` |
| 49 | Added | `v7-day01-restored-034` |
| 50 | Revised | `v7-day01-core-015` |
| 53 | Revised | `v7-day01-restored-046` |
| 54 | Added | `v64-code-04-d01-t04` |
| 56 | Added | `v7-day01-restored-038` |
| 58 | Added | `v7-day01-restored-039` |
| 60 | Revised | `v30-intro-network-operator` |
| 61 | Added | `v7-day01-restored-043` |
| 62 | Revised | `v30-intro-nccl` |
| 64 | Revised | `v7-day01-core-022` |
| 67 | Added | `v64-code-05-d01-t05` |
| 70 | Revised | `v7-day01-core-030` |
| 76 | Added | `v64-code-06-d01-t07` |
| 81 | Revised | `v7-day01-restored-060` |
| 82 | Revised | `v7-day01-restored-061` |
| 85 | Added | `v7-day01-restored-066` |
| 88 | Added | `v64-code-07-d01-t06` |
| 95 | Added | `v7-day02-core-045` |
| 97 | Added | `v7-day02-core-046` |
| 98 | Revised | `v7-day02-core-047` |
| 100 | Added | `v7-day02-core-049` |
| 101 | Added | `v64-code-01-d02-t01` |
| 105 | Revised | `v8-day02-restored-065` |
| 108 | Added | `v64-code-02-d02-t06` |
| 113 | Added | `v7-day02-core-052` |
| 115 | Added | `v7-day02-core-054` |
| 118 | Added | `v64-code-03-d02-t02` |
| 119 | Added | `v64-code-03-d02-t02-2` |
| 123 | Added | `v7-day02-core-058` |
| 124 | Added | `v10-day02-feature-scale-1` |
| 125 | Added | `v10-day02-feature-scale-3` |
| 127 | Added | `v7-day02-core-062` |
| 128 | Added | `v64-code-04-d02-t03` |
| 131 | Added | `v7-day02-core-064` |
| 134 | Revised | `v7-day02-core-067` |
| 136 | Added | `v64-code-05-d02-t04` |
| 138 | Revised | `v7-day02-core-069` |
| 139 | Revised | `v7-day02-core-070` |
| 143 | Revised | `v7-day02-core-073` |
| 144 | Added | `v64-code-06-d02-t05` |
| 147 | Revised | `v7-day02-core-074` |
| 148 | Added | `v7-day02-core-075` |
| 151 | Added | `v7-day02-core-077` |
| 158 | Added | `v7-day03-restored-004` |
| 160 | Revised | `v30-intro-ddp` |
| 161 | Added | `v7-day03-restored-010` |
| 164 | Added | `v7-day03-restored-009` |
| 166 | Added | `v7-day03-restored-011` |
| 169 | Revised | `v7-day03-restored-012` |
| 171 | Added | `v64-code-01-d03-t01` |
| 174 | Added | `v7-day03-core-090` |
| 175 | Added | `v7-day03-restored-033` |
| 176 | Added | `v7-day03-core-091` |
| 177 | Added | `v7-day03-core-093` |
| 178 | Added | `v7-day03-core-094` |
| 179 | Added | `v64-code-02-d03-t03` |
| 182 | Added | `v7-day03-core-084` |
| 183 | Added | `v7-day03-core-085` |
| 185 | Added | `v7-day03-core-087` |
| 188 | Added | `v64-code-03-d03-t02` |
| 190 | Added | `v7-day03-core-095` |
| 191 | Added | `v7-day03-core-096` |
| 194 | Added | `v7-day03-core-099` |
| 197 | Added | `v64-code-04-d03-t04` |
| 199 | Added | `v7-day03-core-104` |
| 200 | Added | `v7-day03-core-108` |
| 203 | Added | `v7-day03-core-110` |
| 204 | Added | `v64-code-05-d03-t05` |
| 206 | Added | `v7-day03-core-111` |
| 208 | Revised | `v7-day03-core-113` |
| 211 | Revised | `v34-synthetic-data-red-teaming` |
| 213 | Added | `v64-code-06-d03-t06-2` |
| 215 | Added | `v7-day03-core-115` |
| 217 | Revised | `v56-promotion-state-machine` |
| 220 | Added | `v64-code-07-d03-t07` |
| 225 | Revised | `v56-intro-release-contract` |
| 227 | Added | `v7-day04-core-124` |
| 228 | Added | `v7-day04-core-125` |
| 229 | Added | `v7-day04-core-126` |
| 232 | Added | `v7-day04-core-128` |
| 234 | Added | `v7-day04-restored-015-b` |
| 235 | Added | `v64-code-01-d04-t01` |
| 238 | Added | `v7-day04-restored-021` |
| 239 | Added | `v64-d04-tf-state` |
| 240 | Added | `v64-d04-tf-modules` |
| 241 | Added | `v64-d04-tf-workflow` |
| 245 | Revised | `v30-intro-flux` |
| 246 | Revised | `v7-day04-core-133` |
| 248 | Added | `v64-code-02-d04-t02` |
| 255 | Revised | `v30-intro-pytest` |
| 257 | Added | `v7-day04-core-143` |
| 258 | Added | `v64-code-03-d04-t03` |
| 260 | Revised | `v7-day04-core-144` |
| 261 | Added | `v7-day04-core-145` |
| 264 | Added | `v7-day04-core-147` |
| 265 | Added | `v64-code-04-d04-t04` |
| 269 | Added | `v7-day04-core-148` |
| 271 | Revised | `v7-day04-core-149` |
| 273 | Added | `v64-code-05-d04-t05` |
| 275 | Revised | `v56-gate-evidence-coverage` |
| 279 | Revised | `v56-gate-decision-workflow` |
| 282 | Added | `v7-day04-core-155` |
| 283 | Revised | `v7-day04-core-156` |
| 286 | Added | `v7-day04-core-157` |
| 287 | Added | `v64-code-07-d04-t07` |
| 291 | Revised | `v21-day05-part-1-intro` |
| 295 | Added | `v7-day05-core-170` |
| 296 | Added | `v7-day05-core-165` |
| 299 | Added | `v7-day05-core-168` |
| 301 | Added | `v64-code-01-d05-t01` |
| 303 | Revised | `v7-day05-core-177` |
| 305 | Added | `v7-day05-core-169` |
| 306 | Added | `v7-day05-core-182` |
| 308 | Added | `v64-code-02-d05-t03` |
| 310 | Revised | `v19-tool-bridge-23` |
| 312 | Added | `v7-day05-restored-018` |
| 313 | Revised | `v7-day05-core-172` |
| 314 | Revised | `v7-day05-restored-021` |
| 316 | Revised | `v7-day05-core-174` |
| 317 | Revised | `v7-day05-restored-024` |
| 320 | Added | `v7-day05-restored-027` |
| 322 | Added | `v64-code-03-d05-t02` |
| 323 | Added | `v64-code-03-d05-t02-2` |
| 327 | Added | `v7-day05-restored-048` |
| 329 | Revised | `v7-day05-core-188` |
| 330 | Added | `v64-code-04-d05-t04` |
| 336 | Added | `v7-day05-core-189` |
| 337 | Revised | `v7-day05-core-192` |
| 338 | Revised | `v7-day05-core-193` |
| 339 | Added | `v64-code-05-d05-t05` |
| 341 | Added | `v7-day05-restored-064` |
| 346 | Revised | `v7-day05-restored-070` |
| 348 | Added | `v64-code-06-d05-t06` |
| 350 | Added | `v7-day05-restored-076` |
| 351 | Added | `v7-day05-restored-077` |
| 352 | Added | `v7-day05-restored-079` |
| 353 | Revised | `v27-capacity-failure-reserves` |
| 354 | Revised | `v7-day05-core-197` |
| 355 | Added | `v64-code-07-d05-t07` |
| 359 | Revised | `v21-day06-part-1-intro` |
| 362 | Revised | `v7-day06-core-218` |
| 367 | Revised | `v30-intro-nsight-compute` |
| 368 | Added | `v7-day06-restored-073` |
| 369 | Added | `v64-code-01-d06-t06` |
| 372 | Revised | `v19-tool-bridge-26` |
| 376 | Added | `v7-day06-restored-012` |
| 377 | Added | `v7-day06-restored-013` |
| 378 | Revised | `v7-day06-core-207` |
| 381 | Added | `v64-code-02-d06-t01` |
| 385 | Added | `v7-day06-restored-017` |
| 387 | Revised | `v7-day06-core-213` |
| 394 | Revised | `v7-day06-core-217` |
| 395 | Added | `v64-code-03-d06-t02` |
| 398 | Revised | `v7-day06-core-223` |
| 402 | Added | `v7-day06-core-230` |
| 403 | Added | `v64-code-04-d06-t07` |
| 405 | Added | `v7-day06-restored-032` |
| 407 | Revised | `v7-day06-restored-034` |
| 408 | Added | `v7-day06-restored-036` |
| 409 | Added | `v7-day06-restored-037` |
| 410 | Revised | `v7-day06-restored-038` |
| 414 | Added | `v64-code-05-d06-t03` |
| 419 | Added | `v7-day06-restored-043` |
| 420 | Added | `v7-day06-restored-044` |
| 421 | Added | `v7-day06-restored-045` |
| 423 | Added | `v64-code-06-d06-t04` |
| 425 | Added | `v7-day06-restored-055` |
| 426 | Revised | `v7-day06-restored-058` |
| 427 | Added | `v7-day06-restored-059` |
| 428 | Added | `v7-day06-restored-060` |
| 430 | Added | `v7-day06-restored-062` |
| 431 | Added | `v7-day06-restored-063` |
| 433 | Added | `v64-code-07-d06-t05` |
| 434 | Added | `v64-d06-order` |
| 435 | Added | `v64-d06-worked` |
| 438 | Revised | `v54-day07-architecture` |
| 442 | Revised | `v7-day07-core-244` |
| 446 | Added | `v7-day07-restored-011` |
| 447 | Added | `v64-code-01-d07-t01` |
| 449 | Added | `v7-day07-core-245` |
| 452 | Added | `v7-day07-core-249` |
| 454 | Added | `v7-day07-core-250` |
| 456 | Added | `v7-day07-core-251` |
| 457 | Revised | `v7-day07-core-253` |
| 458 | Added | `v7-day07-core-254` |
| 459 | Added | `v64-code-02-d07-t02` |
| 461 | Added | `v7-day07-restored-035` |
| 462 | Added | `v7-day07-restored-036` |
| 464 | Added | `v7-day07-restored-040` |
| 465 | Added | `v7-day07-restored-041` |
| 471 | Added | `v64-code-03-d07-t04` |
| 476 | Added | `v7-day07-restored-030` |
| 482 | Revised | `v7-day07-restored-031` |
| 483 | Added | `v64-code-04-d07-t03` |
| 486 | Added | `v7-day07-restored-048` |
| 488 | Added | `v7-day07-restored-050` |
| 490 | Added | `v7-day07-restored-053` |
| 494 | Added | `v7-day07-restored-057` |
| 502 | Added | `v64-code-06-d07-t06` |
| 504 | Added | `v7-day07-restored-067` |
| 505 | Added | `v7-day07-restored-068` |
| 507 | Added | `v7-day07-restored-070` |
| 509 | Added | `v7-day07-restored-073` |
| 510 | Added | `v64-code-07-d07-t07` |
| 515 | Added | `v7-day07-restored-077` |
| 516 | Revised | `v7-day07-restored-078` |
| 517 | Added | `v7-day07-restored-079` |
| 518 | Added | `v7-day07-restored-080` |
| 520 | Added | `v64-code-08-d07-t08` |
| 524 | Revised | `v7-day07-core-267` |
| 528 | Added | `v7-day07-core-275` |
| 529 | Added | `v7-day07-core-276` |
| 531 | Added | `v64-code-09-d07-t09` |
| 533 | Revised | `v65-ar-why` |
| 534 | Added | `v65-ar-landscape` |
| 535 | Added | `v65-ar-tokens` |
| 536 | Added | `v65-ar-serving` |
| 537 | Added | `v65-ar-normalize` |
| 538 | Added | `v65-ar-eval` |
| 539 | Added | `v64-code-10-d07-arabic` |
| 543 | Revised | `v21-day08-part-2-intro` |
| 546 | Added | `v7-day08-core-284` |
| 547 | Added | `v7-day01-restored-071` |
| 548 | Added | `v7-day08-core-285` |
| 551 | Added | `v64-code-01-d08-t01` |
| 556 | Revised | `v7-day08-core-290` |
| 558 | Added | `v64-code-02-d08-t02` |
| 560 | Revised | `v7-day08-core-293` |
| 566 | Revised | `v7-day08-core-298` |
| 567 | Added | `v64-code-03-d08-t03` |
| 568 | Added | `v64-code-03-d08-t03-2` |
| 573 | Revised | `v7-day08-core-302` |
| 575 | Added | `v64-code-04-d08-t04` |
| 578 | Added | `v10-day08-cost-1` |
| 579 | Added | `v10-day08-cost-2` |
| 580 | Added | `v7-day01-core-036` |
| 581 | Revised | `v30-intro-opencost` |
| 582 | Revised | `v29-gpu-telemetry-cost-attribution` |
| 583 | Added | `v64-code-05-d08-t05` |
| 585 | Added | `v7-day08-core-306` |
| 586 | Added | `v7-day08-core-307` |
| 587 | Added | `v7-day08-core-308` |
| 590 | Added | `v7-day08-core-310` |
| 591 | Added | `v7-day08-core-311` |
| 593 | Added | `v64-code-06-d08-t06` |
| 595 | Added | `v7-day08-core-313` |
| 599 | Revised | `v7-day08-core-312` |
| 600 | Added | `v64-code-07-d08-t07` |
| 602 | Revised | `v7-day06-core-235` |
| 603 | Added | `v64-d08-fanout` |
| 604 | Added | `v64-d08-routing` |
| 606 | Added | `v64-d08-noisy` |
| 607 | Added | `v64-d08-bottleneck` |
| 609 | Added | `v64-code-08-d08-t08` |
| 611 | Added | `v65-op-why` |
| 612 | Added | `v65-op-bundle` |
| 613 | Added | `v65-op-mirror` |
| 614 | Added | `v65-op-operate` |
| 615 | Added | `v64-code-09-d08-onprem` |
| 622 | Revised | `v7-day09-restored-004` |
| 624 | Added | `v7-day09-restored-005` |
| 625 | Revised | `v30-intro-prometheus` |
| 626 | Revised | `v30-intro-thanos` |
| 630 | Revised | `v30-intro-alertmanager` |
| 631 | Revised | `v7-day09-core-324` |
| 632 | Added | `v7-day09-core-325` |
| 633 | Added | `v64-code-01-d09-t01` |
| 637 | Added | `v7-day09-core-331` |
| 638 | Revised | `v7-day09-core-332` |
| 639 | Revised | `v7-day09-core-333` |
| 640 | Added | `v7-day09-core-337` |
| 641 | Added | `v7-day09-core-335` |
| 642 | Added | `v64-code-02-d09-t02` |
| 644 | Added | `v7-day09-restored-064` |
| 645 | Revised | `v7-day09-restored-065` |
| 646 | Added | `v7-day09-restored-066` |
| 647 | Added | `v7-day09-restored-067` |
| 649 | Revised | `v7-day09-restored-069` |
| 651 | Added | `v64-code-03-d09-t06` |
| 653 | Revised | `v7-day09-core-339` |
| 655 | Added | `v7-day09-core-342` |
| 656 | Added | `v7-day09-core-343` |
| 657 | Revised | `v30-intro-evidently` |
| 660 | Added | `v7-day09-core-346` |
| 661 | Added | `v64-code-04-d09-t03` |
| 663 | Added | `v7-day09-core-347` |
| 664 | Revised | `v56-evaluation-sampling-contract` |
| 665 | Added | `v7-day09-core-348` |
| 666 | Revised | `v7-day09-core-349` |
| 667 | Revised | `v56-evaluation-delayed-outcomes` |
| 668 | Added | `v64-code-05-d09-t04` |
| 670 | Added | `v7-day09-core-351` |
| 671 | Added | `v7-day09-core-352` |
| 673 | Added | `v7-day09-core-354` |
| 674 | Added | `v7-day09-core-355` |
| 676 | Added | `v64-code-06-d09-t05` |
| 678 | Added | `v7-day09-restored-074` |
| 679 | Added | `v7-day09-restored-076` |
| 682 | Added | `v7-day09-restored-078` |
| 683 | Added | `v7-day09-restored-079` |
| 684 | Added | `v7-day09-restored-081` |
| 685 | Added | `v64-code-07-d09-t07` |
| 687 | Added | `v7-day09-restored-086` |
| 688 | Revised | `v7-day09-restored-087` |
| 689 | Added | `v7-day09-restored-088` |
| 691 | Added | `v7-day09-restored-091` |
| 692 | Added | `v7-day09-restored-092` |
| 693 | Added | `v7-day09-restored-093` |
| 694 | Added | `v64-code-08-d09-t08` |
| 697 | Revised | `v54-day10-architecture` |
| 699 | Revised | `v21-day10-part-3-intro` |
| 701 | Added | `v7-day10-core-364` |
| 702 | Revised | `v7-day10-core-367` |
| 703 | Added | `v7-day10-core-368` |
| 704 | Added | `v7-day10-core-370` |
| 706 | Added | `v64-d10-strategies` |
| 707 | Added | `v64-d10-bluegreen` |
| 708 | Added | `v64-code-01-d10-t01` |
| 710 | Added | `v7-day10-core-372` |
| 711 | Revised | `v7-day10-core-373` |
| 713 | Added | `v7-day10-core-375` |
| 715 | Revised | `v7-day10-core-377` |
| 716 | Added | `v64-code-02-d10-t02` |
| 718 | Added | `v7-day10-core-378` |
| 719 | Added | `v7-day10-core-379` |
| 721 | Added | `v7-day10-restored-034` |
| 722 | Revised | `v7-day10-core-383` |
| 723 | Added | `v7-day10-core-386` |
| 724 | Added | `v64-d10-vulnscan` |
| 725 | Added | `v64-d10-vulntriage` |
| 726 | Added | `v64-code-03-d10-t03` |
| 728 | Added | `v7-day10-core-387` |
| 730 | Revised | `v7-day10-core-389` |
| 731 | Added | `v7-day10-core-390` |
| 732 | Revised | `v7-day10-core-391` |
| 733 | Added | `v64-code-04-d10-t04` |
| 734 | Added | `v64-code-04-d10-t04-2` |
| 738 | Added | `v7-day10-restored-053` |
| 739 | Added | `v7-day10-restored-055` |
| 740 | Added | `v7-day10-restored-058` |
| 741 | Added | `v7-day10-core-392` |
| 742 | Added | `v64-code-05-d10-t05` |
| 744 | Revised | `v7-day10-restored-063` |
| 746 | Added | `v7-day10-restored-065` |
| 747 | Added | `v7-day10-restored-066` |
| 749 | Added | `v7-day10-restored-070` |
| 750 | Added | `v7-day10-core-394` |
| 751 | Added | `v64-code-06-d10-t06` |
| 753 | Revised | `v19-tool-bridge-37` |
| 754 | Added | `v7-day10-restored-082` |
| 755 | Revised | `v7-day10-restored-083` |
| 757 | Revised | `v7-day10-restored-085` |
| 758 | Added | `v7-day10-restored-087` |
| 759 | Added | `v64-code-07-d10-t08` |
| 765 | Added | `v7-day10-restored-090` |
| 766 | Revised | `v7-day10-restored-091` |
| 767 | Added | `v7-day10-restored-094` |
| 768 | Added | `v64-code-08-d10-t09` |
| 771 | Added | `v7-day10-core-396` |
| 772 | Revised | `v7-day10-core-397` |
| 774 | Added | `v7-capstone-restored-008` |
| 776 | Added | `v64-code-09-d10-t07` |
| 778 | Added | `v65-sa-map` |
| 779 | Added | `v65-sa-pdpl` |
| 780 | Added | `v65-sa-draft` |
| 782 | Added | `v65-sa-nca` |
| 783 | Added | `v65-sa-ethics` |
| 784 | Added | `v64-code-10-d10-saudi` |

# MLOps classroom slides v3.0

This edition addresses the 96 findings in MLOps_v2.9_Final_Review.html on 83 slides. Slide 1 carries the new version number and retains the November 2026 course date. The 788-slide order, 16:9 theme, vector artwork and editable LaTeX diagrams are preserved.

## How to build

Compile main.tex with XeLaTeX and allow latexmk to complete all passes for navigation and diagram positioning. The ten daily entry points share the same sources. See README-OVERLEAF.md for setup.

## Code and examples

The repository snapshot is 689be4ac. Code-examples.csv lists the updated ranges for the 86 indexed excerpts. Slides 613 and 707 contain the four additional illustrative code blocks. Python and other executable statements are unchanged. Explanatory comments and excerpt boundaries were edited for teaching. Use complete repository files to run the labs.

- Slide 19 includes the node selector and qualifies the queue default.
- Slide 575 ends at the fallback policy. Its caption states the trigger target and the complete query remains in the repository.
- Slide 633 shows the complete request-rate and p95 expressions. The omission marker skips the error-ratio rule.
- Slide 708 shows the 10% weight and the first two-minute pause. The omission marker skips the analysis arguments.
- Slide 768 includes the API version of the displayed ExternalSecret and excludes the next resource.

## Review index

The list follows the finding order in the review. Slide numbers refer to the combined PDF. The slide source contains the exact final wording.

1. Slide 19 (Technical) — Qualify default queue selection.
2. Slide 19 (Code display) — Show the GPU pool selector and locate the remaining settings in the manifest.
3. Slide 59 (Wording) — Scope the leaf mapping to a unit and clarify same-rail traffic.
4. Slide 60 (Layout) — Protect names and short word fragments from line breaks.
5. Slide 62 (Layout) — Protect names and short word fragments from line breaks.
6. Slide 67 (Wording) — Identify each byte contribution and the extra memory for gradients.
7. Slide 74 (Layout) — Protect names and short word fragments from line breaks.
8. Slide 115 (Layout) — Shorten partition marks below the text.
9. Slide 118 (Code display) — Use whitespace-aware code wrapping for channel.
10. Slide 124 (Layout) — Shorten partition marks below the text.
11. Slide 141 (Layout) — Protect names and short word fragments from line breaks.
12. Slide 150 (Layout) — Protect names and short word fragments from line breaks.
13. Slide 152 (Code display) — Use whitespace-aware code wrapping for cached and error.
14. Slide 158 (Layout) — Protect names and short word fragments from line breaks.
15. Slide 170 (Wording) — Specify the asynchronous checkpoint scheduling decision.
16. Slide 170 (Layout) — Protect names and short word fragments from line breaks.
17. Slide 186 (Layout) — Protect names and short word fragments from line breaks.
18. Slide 199 (Wording) — Remove the duplicate deprecation badge.
19. Slide 212 (Wording) — Describe random sampling from the unselected pool.
20. Slide 223 (Wording) — Name the configuration files and charts tracked in version control.
21. Slide 228 (Layout) — Shift CD and CT headings clear of the incoming lines.
22. Slide 237 (Layout) — Protect names and short word fragments from line breaks.
23. Slide 255 (Layout) — Protect names and short word fragments from line breaks.
24. Slide 261 (Technical) — Distinguish scheduled attempts from guaranteed retraining.
25. Slide 285 (Layout) — Protect names and short word fragments from line breaks.
26. Slide 314 (Layout) — Protect names and short word fragments from line breaks.
27. Slide 336 (Layout) — Place the client label beside the connector.
28. Slide 350 (Wording) — Replace the incident ranking with a CPU threshold example.
29. Slide 352 (Wording) — Separate the assumed mean from measured p99.
30. Slide 369 (Technical) — Include session creation and the first inference in cold-start time.
31. Slide 369 (Code display) — Use whitespace-aware code wrapping for CPUExecutionProvider.
32. Slide 381 (Code display) — Use whitespace-aware code wrapping for CPUExecutionProvider.
33. Slide 389 (Layout) — Protect names and short word fragments from line breaks.
34. Slide 392 (Layout) — Protect names and short word fragments from line breaks.
35. Slide 393 (Layout) — Protect names and short word fragments from line breaks.
36. Slide 403 (Code display) — Use whitespace-aware code wrapping for min_f1_ratio_to_fp32 and max_disagreement.
37. Slide 409 (Layout) — Explain the timeline separators and keep field names intact.
38. Slide 409 (Layout) — Protect names and short word fragments from line breaks.
39. Slide 418 (Layout) — Protect names and short word fragments from line breaks.
40. Slide 419 (Layout) — Shorten partition marks below the text.
41. Slide 428 (Layout) — Shorten partition marks below the text.
42. Slide 433 (Code display) — Use whitespace-aware code wrapping for inf.
43. Slide 440 (Layout) — Protect names and short word fragments from line breaks.
44. Slide 453 (Layout) — Protect names and short word fragments from line breaks.
45. Slide 456 (Wording) — Consolidate the placement instructions.
46. Slide 456 (Technical) — Measure latency and error rates on the actual workload.
47. Slide 459 (Technical) — Document the character-count heuristic and its digits-only limitation.
48. Slide 462 (Technical) — Distinguish per-token KV size from memory available for concurrency.
49. Slide 471 (Technical) — Explain per-precision filtering and the default sequence count.
50. Slide 471 (Technical) — Distinguish standard cache arithmetic from the MLA branch.
51. Slide 473 (Layout) — Protect names and short word fragments from line breaks.
52. Slide 496 (Wording) — Label the factors in the KV calculation.
53. Slide 523 (Layout) — Protect names and short word fragments from line breaks.
54. Slide 536 (Wording) — Identify the four-GPU comparison and the surviving replica.
55. Slide 538 (Technical) — Distinguish Arabic-block matches from letters.
56. Slide 539 (Technical) — Define the ratio and the digits-only counterexample.
57. Slide 550 (Layout) — Separate utilization, demand and replica counts.
58. Slide 572 (Layout) — Protect names and short word fragments from line breaks.
59. Slide 575 (Technical) — Separate replica minimum from placement.
60. Slide 575 (Technical) — Identify queued and in-flight work and the trigger target.
61. Slide 575 (Technical) — Explain the fallback floor and current replica count.
62. Slide 587 (Layout) — Increase diagram label size and check clearance.
63. Slide 596 (Wording) — Relate the operation key to committed progress and sink guarantees.
64. Slide 615 (Technical) — Separate local verification from the registry digest check.
65. Slide 615 (Code display) — Use whitespace-aware code wrapping for MISMATCH.
66. Slide 627 (Layout) — Protect names and short word fragments from line breaks.
67. Slide 628 (Layout) — Protect names and short word fragments from line breaks.
68. Slide 633 (Code display) — Show complete rate and percentile rules.
69. Slide 641 (Layout) — Increase diagram label size and check clearance.
70. Slide 644 (Wording) — Distinguish available metrics from optional vLLM telemetry.
71. Slide 645 (Wording) — Name the MFU flag and explain the denominator.
72. Slide 646 (Layout) — Increase diagram label size and check clearance.
73. Slide 648 (Layout) — Protect names and short word fragments from line breaks.
74. Slide 651 (Technical) — Identify the classification as a heuristic and list follow-up checks.
75. Slide 651 (Code display) — Use whitespace-aware code wrapping for sm_active.
76. Slide 655 (Technical) — Distinguish provisional and mature outcomes and identify the eligible cohort.
77. Slide 655 (Layout) — Increase diagram label size and check clearance.
78. Slide 657 (Layout) — Protect names and short word fragments from line breaks.
79. Slide 660 (Wording) — Qualify the selection bias claim.
80. Slide 663 (Technical) — Clarify shadow replies, side effects and resource contention.
81. Slide 664 (Layout) — Protect names and short word fragments from line breaks.
82. Slide 676 (Technical) — Distinguish positive vector totals from empty bins.
83. Slide 683 (Layout) — Give absolute burst and page times and assumptions.
84. Slide 683 (Layout) — Increase diagram label size and check clearance.
85. Slide 685 (Wording) — Identify who is paged and which windows trigger it.
86. Slide 687 (Layout) — Keep the playbook heading clear of the arrow.
87. Slide 687 (Wording) — Restore the working release during an outage.
88. Slide 701 (Wording) — Keep shadow responses out of the live reply.
89. Slide 704 (Layout) — Number only the three traffic stages.
90. Slide 708 (Technical) — Explain the zero-based analysis index and show the first two steps.
91. Slide 713 (Layout) — Shorten partition marks below the text.
92. Slide 723 (Wording) — Specify the OWASP edition and connect monitoring at the node border.
93. Slide 738 (Technical) — Apply Article 99 turnover rules and the SME exception.
94. Slide 741 (Technical) — Explicitly compare rates across groups.
95. Slide 762 (Layout) — Protect names and short word fragments from line breaks.
96. Slide 768 (Code display) — Display a single YAML resource with its own API version.

---

# MLOps classroom slides v2.9

This release addresses all 571 recommendations from MLOps_v2.8_Language_Review.xlsx on 486 slides. The 788 slides retain their original order. The cover uses version 2.9 and retains the November 2026 course date.

Some revisions use shorter wording to fit the existing cards, tables and diagram labels. On slides 640 and 767, captions and connector labels remain separate. The roofline annotation on slide 405 moves clear of the chart boundary. Slide 67 uses less trailing space. Source notes on slides 212, 323, 575, 651, 661, 668, 676 and 776 sit 1 mm lower to leave room for the explanations.

Across 90 code blocks, only nine comments and one docstring changed, on slides 128, 212, 258, 395, 575, 661, 694 and 768. Executable statements and the repository reference file are unchanged.

Compile main.tex with XeLaTeX for the combined course. See README-OVERLEAF.md for daily builds.

## Review coverage

Each range below refers to the numbered slides in the combined PDF. Counts include titles and diagram text.

| Slides | Slides revised | Recommendations addressed |
|---|---:|---:|
| 1–100 | 72 | 98 |
| 101–200 | 56 | 61 |
| 201–300 | 67 | 79 |
| 301–400 | 52 | 57 |
| 401–500 | 56 | 60 |
| 501–600 | 62 | 73 |
| 601–700 | 65 | 77 |
| 701–788 | 56 | 66 |
| Total | 486 | 571 |

---

# MLOps classroom slides v2.8

The combined course contains 788 slides in the same order as v2.7. This release revises 55 editable diagram slides. The daily builds share the same sources. Compile main.tex with XeLaTeX.

## Technical corrections

| Slide | Change |
|---|---|
| 26 | Show the static CDI specification and the in-memory JIT-CDI path separately. Retain the dashed legacy hook. |
| 115 | Draw separate save and restore paths between the streaming job and its checkpoint. Replayed records reach the transactional sink through the job. |
| 185 | Use study.optimize() for the heartbeat example. Distinguish RDB stale-trial detection, configured retries, intermediate reporting and the pruning decision. |
| 206 | Show version resolution and deployment or reload before serving the promoted model. |
| 625 | Direct the periodic scrape request from Prometheus to exporters and the dashboard query from Grafana to Prometheus. |
| 641 | Route spans by trace ID through the tail sampler. Export logs and metrics independently. Give the three pod inputs separate ports. |
| 644 | Route rule definitions to Prometheus for evaluation. Prometheus sends alerts to Alertmanager. |

## Additional diagram changes

| Slides | Change |
|---|---|
| 5 | Align operations control and telemetry feedback with the Kubernetes and data-plane rows. |
| 34, 51, 70, 80, 123, 130, 135, 231, 430, 580, 704, 738, 770 | Align transfers and allocate individual connection points for related steps. |
| 71, 292, 508 | Anchor verification and serving paths to visible boxes. Show the distinct adapter governance inputs. |
| 96, 111, 160, 167, 186, 245, 486 | Separate branches at the receiver and avoid drawing over a shared final arrow. |
| 97, 219, 238, 270, 327, 505 | Give labels and arrowheads clear space. Show adapter cold loading from object storage into the host tier. |
| 155, 223, 352, 358, 419, 450, 524, 542, 581, 595, 618, 673, 697, 765, 767 | Use aligned or right-angle paths for feedback, control, reference and data connections. |
| 624 | Distinguish scrape and dashboard requests from telemetry export, including alerts and evaluation metrics. |
| 754 | Place incident labels beneath the affected CI and build stages. |
| 774 | Separate retrieval and model request/response arrows. Distinguish orchestrator guardrails from trace export. |

## References for instructors

- [NVIDIA Container Toolkit CDI](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/1.20.3/cdi-support.html)
- [Spark Structured Streaming](https://spark.apache.org/docs/latest/streaming/apis-on-dataframes-and-datasets.html)
- [Optuna RDBStorage](https://optuna.readthedocs.io/en/stable/reference/generated/optuna.storages.RDBStorage.html) and [trial pruning](https://optuna.readthedocs.io/en/stable/reference/generated/optuna.TrialPruned.html)
- [MLflow registry workflows](https://www.mlflow.org/docs/latest/ml/model-registry/workflow)
- [Prometheus overview](https://prometheus.io/docs/introduction/overview/), [Operator resources](https://prometheus-operator.dev/docs/api-reference/api/) and [Alertmanager](https://prometheus.io/docs/alerting/latest/alertmanager/)
- [OpenTelemetry gateway deployment](https://opentelemetry.io/docs/collector/deploy/gateway/)

---

# MLOps classroom slides v2.7

The nine revised diagrams remain editable in TeX. Compile main.tex with XeLaTeX for the complete course or select a daily entry point. The combined deck retains 788 slides.

| Slide | What the arrows show |
|---|---|
| 17 | Separate control loops connect Kueue, Trainer, controllers and the scheduler to the API server. The kubelet interacts with GPU device services and calls the runtime through CRI. |
| 33 | Each LocalQueue references a ClusterQueue. The cohort permits borrowing under its policy. Both queues reference the same example resource flavor. |
| 45 | The two panels compare alternatives. One policy branch applies to a failure, based on the first matching rule. The actions shown are examples. |
| 56 | The logical H100 example separates bidirectional PCIe links from the NVLink fabric. Server wiring, storage attachment and DPU availability vary. |
| 59 | Each illustrated server has a distinct NIC link to each corresponding rail leaf. The spine connects leaf groups. |
| 81 | Repair leads back to burn-in. The node returns to service after validation. |
| 425 | All five illustrative limits contribute to the minimum. The camera budget reserves 25% of the limiting capacity. |
| 626 | Thanos Query issues requests to both StoreAPI endpoints. The sidecar uploads blocks and Store Gateway issues reads. Response arrows are omitted. |
| 771 | Findings return to the checklist. An approved launch leads to review, and a material change triggers risk reassessment. |

## Technical references

- [Kubernetes scheduling](https://kubernetes.io/docs/concepts/scheduling-eviction/kube-scheduler/), [device plugins](https://kubernetes.io/docs/concepts/extend-kubernetes/compute-storage-net/device-plugins/) and [node draining](https://kubernetes.io/docs/tasks/administer-cluster/safely-drain-node/)
- [Kubeflow Trainer job templates](https://trainer.kubeflow.org/en/latest/operator-guides/job-template.html), [Kueue admission](https://kueue.sigs.k8s.io/docs/concepts/admission/) and [JobSet failure policy](https://jobset.sigs.k8s.io/docs/tasks/failure_policy/)
- [NVIDIA DGX H100/H200](https://docs.nvidia.com/dgx/dgxh100-user-guide/dgxh100-user-guide.pdf), [HGX B300](https://docs.nvidia.com/reference-architectures/hgx-ai-factory/components) and [DGX SuperPOD B200](https://docs.nvidia.com/dgx-superpod/reference-architecture-scalable-infrastructure-b200/latest/)
- [NVIDIA NVDEC application note](https://docs.nvidia.com/video-technologies/video-codec-sdk/13.0/nvdec-application-note/index.html)
- [Thanos architecture and data paths](https://thanos.io/v0.27/thanos/quick-tutorial.md/)

---

# MLOps classroom slides v2.6

This release revises 13 editable TikZ diagrams and retains the 788-slide sequence. Compile main.tex with XeLaTeX for the combined deck. The ten daily files use the same diagram sources.

| Slide | Diagram revision |
|---|---|
| 61 | Move direct DMA and cuFile labels beside the vertical arrows. |
| 71 | Give the protected CPU–GPU connection its own line below the label inside the trust boundary. |
| 95 | Separate the orchestrator boxes and place the acquisition date above the dashed Prefect-to-Dagster arrow. |
| 123 | Increase the distance between stores and move the materialization label beside the downward arrow. |
| 174 | Expose the model lifecycle arrows and separate the dataset and evaluation labels from their connectors. |
| 199 | Allow space above the CI and approval transitions for their labels. |
| 215 | Route the dashed rollback path below monitoring and back into production. |
| 299 | Keep CloudEvents and RPC labels clear of service borders and arrows. |
| 376 | Move the TensorRT build call beside the arrow leading to the serialized engine. |
| 475 | Widen the gateway-to-router connection to accommodate HTTP / SSE. |
| 587 | Attach both replication paths to the artifact store. Show Kafka topic mirroring separately and explain recovery objectives in a dedicated note. |
| 665 | Feed live scores and the golden dataset into canary analysis. Route promotion or rollback to deployment and keep CI as a separate gate. |
| 713 | Identify the gate report as the comparator output and leave the arrow unobstructed. |

The repository examples, code index, restored shapes and prior technical corrections are retained.

---

# MLOps classroom slides v2.5

This edition restores visual distinctions in 12 editable TikZ diagrams. All 788 slides keep their original sequence and navigation. Compile main.tex with XeLaTeX for the combined deck. The daily files use the same diagram sources.

| Slide | Visual changes and retained behavior |
|---|---|
| 56 | Eight GPU nodes connect separately to the PCIe switches and NVSwitch fabric. |
| 97 | The dashed Vertex AI route, rounded API service and ML Metadata cylinder distinguish the deployment options and the cache path. Cache hits reuse prior outputs. Only misses run the component Pod. |
| 419 | A shaded boundary groups the DeepStream GPU stages. Camera inputs, publishing service and event queue have distinct shapes. The branch junction separates display and messaging. |
| 428 | The camera registry uses a cylinder. Dashed control paths connect placement services, while solid paths carry video and events. |
| 450 | Dashed alternate deployments and a circuit-breaker note distinguish retries from fallback choices. |
| 454 | The retrieval flow uses a query actor, encoder tag, search index cylinder and operations note. |
| 524 | The dashed worker enclosure separates restartable computation from saved state. Cylinders represent memory and checkpoints. External tools sit behind the MCP gateway. Refunds above the default SAR 100 threshold need approval before execution. Rejection returns to the LLM. Gateway and CRM limits remain SAR 300 and SAR 500. |
| 529 | A labeled feedback arrow and a separate span annotation retain the aligned trace hierarchy and the 9,890-token total. |
| 595 | Notes distinguish detection signals and recovery actions. The failure path still requires remediation and verification. |
| 673 | Dashed paths mark urgent mitigation and baseline updates. A note separates the monitoring guidance from the decision flow. |
| 703 | The diagram restores separate stable and canary Pods, repository and metric store cylinders, and the rounded gateway. GitOps sync, rollout reconciliation, queries and results remain separate. |
| 765 | Dashed external systems and the etcd cylinder clarify the boundary between providers and Kubernetes. The API server and kubelet mediate Secret delivery. |

The code blocks and Code-examples.csv are unchanged from v2.4. Prior release notes follow.

---

## Previous release v2.4

The combined deck retains all 788 slides, their labels and the original ten-day order. Open main.tex with XeLaTeX. The ten daily entry points use the same sources. The changes below cover 51 slides. A slide can appear in several categories.

## Diagrams and technical corrections

| Slide | Change |
|---|---|
| 56 | Separate host PCIe from the NVLink and NVSwitch GPU fabric. Distinguish the H100 example from the later platform comparison. |
| 97 | Separate cached output reuse from component execution. Keep the alternative Vertex AI route independent. |
| 100 | Route the Airflow triggerer connection above the worker box. |
| 135 | Connect the four quarantine and reconciliation steps in order. |
| 185 | Start worker connections at the box boundaries. |
| 238 | Connect Apply to the provider API and show locked state access separately. |
| 381 | Explain the model, hardware, version, precision, profile and build settings that determine engine reuse. |
| 419 | Add a junction separating display and event paths. |
| 428 | Separate assignment control and telemetry from video and event transport. |
| 450 | Give context overflow a separate route away from the circuit breaker. |
| 524 | Gate refunds over the default SAR 100 threshold before execution. Denied refunds return to the agent. Preserve the SAR 300 gateway and SAR 500 CRM limits. See Code/labs/C07.2-agent-operations/agent/agent.py, lines 127–172. |
| 529 | Align child spans. The illustrated calls use 2,020 + 3,610 + 4,260 = 9,890 tokens. Report the separate cost distribution in dollars. |
| 595 | Require remediation and verification following escalation. Only a successful check returns to healthy operation. |
| 703 | Separate GitOps sync from rollout reconciliation. Show a query to Prometheus and a distinct return path for measurements. |
| 728, 731 | Route audit links outside documentation and production nodes. |
| 765 | Show API access and kubelet delivery of Secret volumes. Keep Vault audit traffic separate from etcd storage. |

## Code and layout

- The 86 indexed examples match the supplied slides-fix snapshot at commit 689be4ac31937b7bcb14dad4a4859e5096ec89bb. Code-examples.csv maps 1,165 displayed source lines to their original files. Excerpts omit surrounding context and may adjust indentation or comments. Run labs from their repository files. The comparison was static and excluded infrastructure and GPU execution.
- Revised excerpts on slides 128, 136, 220, 308, 348, 381, 403, 459, 510, 520, 551, 600 and 609 end at complete statements. Slides 381 and 403 use Python highlighting. Slide 308 separates the queue method from handler logic. Slide 459 shows the guardrail functions and explains the failed-draft response. Slide 520 identifies streamed chunks as a proxy for token timing.
- Adjusted source-note spacing on slides 19, 29, 59, 76, 118, 128, 212, 220, 248, 273, 323, 330, 348, 369, 423, 471, 520, 551, 575, 633, 651 and 708.
- Enlarged or rearranged diagrams on slides 405, 419, 428, 450, 454, 486, 524, 529, 595, 673 and 774. The charts and diagrams remain editable in LaTeX.

## Instructor references

- [Terraform state](https://developer.hashicorp.com/terraform/language/state)
- [ONNX Runtime TensorRT execution provider](https://onnxruntime.ai/docs/execution-providers/TensorRT-ExecutionProvider.html)
- [Argo Rollouts FAQ](https://argo-rollouts.readthedocs.io/en/stable/FAQ/)
- [Argo Rollouts Prometheus measurements](https://argo-rollouts.readthedocs.io/en/stable/analysis/prometheus/)
- [Kubernetes Secrets](https://kubernetes.io/docs/concepts/configuration/secret/)

---

## Previous release v2.3

This release preserves the ten-day sequence, 788 slide labels, day and topic navigation, and editable LaTeX and TikZ sources. Compile main.tex with XeLaTeX. Allow the auxiliary files to stabilize before reviewing headers and source notes.

## Repository comparison

The source is the supplied KAUST-Academy/2026_Tahakom_MLOps slides-fix snapshot at commit 689be4ac31937b7bcb14dad4a4859e5096ec89bb. Code-examples.csv gives one-based line numbers relative to the repository root. Each of its 86 excerpts is intended to illustrate part of a lab. Lines may be omitted, indentation adjusted and comments shortened. On slide 716 the two long selector lists wrap after a comma. Their PromQL is equivalent to the source query, including the zero fallback. The four illustrative blocks on slides 613 and 707 are configuration examples outside the file-backed index.

The review compared source text and checked the canary query separately. The complete infrastructure and GPU labs were not executed. The underlying repository is unchanged.

## Technical corrections

| ID | Slides | Teaching change |
|---|---|---|
| T01 | 115 | Distinguish checkpoint recovery from the offset choice for a new Spark streaming query. |
| T02 | 179 | Describe lineage tags as evidence. Require an explicit check to block registration when tags are missing. |
| T03 | 204, 235 | Show approval mode and separate the run initiator from the deployment reviewer. |
| T04 | 239, 241 | Separate state reads, writes, lock permissions and provider authorization. |
| T05 | 241 | Explain that exit code 2 indicates a successful plan with proposed changes. |
| T06 | 716 | Restore the missing series fallback and distinguish zero errors from absent traffic. |
| T07 | 304–305 | Distinguish SageMaker service guidance from the InvokeEndpoint API reference. |
| T08 | 305 | Apply both the Batch API request count and file size limits. |
| T09 | 305 | Separate the lab’s queue and status endpoint from production expiry, retry and dead-letter policies. |
| T10 | 376 | Draw the TensorRT runtime engine and optional build cache as separate artifacts. |
| T11 | 403 | Distinguish calibration data identity from the conditions for a reproducible build. |
| T12 | 502 | Compare TP2 and DP2 under matched loads and measure the outcome. |
| T13 | 505, 507 | Explain that the per-batch limit counts distinct adapters. |
| T14 | 590 | Count the initial call separately from allowed retries. |
| T15 | 647 | Separate DCGM counters, serving metrics, derived utilization and Kubernetes allocation data. |
| T16 | 524, 531, 726, 783 | Align the default SAR 100 approval threshold with independent SAR 300 gateway and SAR 500 CRM caps. |
| T17 | 681–685 | For steady traffic over 28 days, 14.4 × 1/672 gives 2.14% and 6 × 6/672 gives 5.36%. The earlier example uses 30 days. |
| T18 | 734, 779, 784 | Limit X3 claims to declared locations, Kafka configuration and sandbox region checks. |

## Readability and diagram changes

- Refit code, explanations and source notes on slides 54, 88, 101, 136, 179, 322, 395, 433, 447, 483, 492, 502, 558, 642, 685, 694, 716, 759 and 784.
- Reroute or reposition annotations on slides 97, 100, 320, 524, 595, 640 and 731. Slide 464 traces the shared KV blocks and the fork’s copy-on-write path with a single node per physical block in use.
- Correct spacing and chart text on slides 464, 681 and 683. Keep benchmark filenames intact on slide 502 and wrap the canary query at selector boundaries on slide 716.
- Restore excerpt context on slides 108, 179, 204, 280, 355, 734 and 784. Clarify the readiness probe on slide 447 and the precision-first ordering on slide 483.

## Additional instructor references

- [Spark Kafka starting offsets](https://spark.apache.org/docs/latest/streaming/structured-streaming-kafka-integration.html)
- [GitHub Actions contexts](https://docs.github.com/en/actions/reference/workflows-and-actions/contexts)
- [Terraform S3 state and locking](https://developer.hashicorp.com/terraform/language/backend/s3)
- [Terraform plan exit codes](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [PromQL operators](https://prometheus.io/docs/prometheus/latest/querying/operators/)
- [SageMaker inference options](https://docs.aws.amazon.com/sagemaker/latest/dg/deploy-model-options.html)
- [InvokeEndpoint reference](https://docs.aws.amazon.com/sagemaker/latest/APIReference/API_runtime_InvokeEndpoint.html)
- [OpenAI Batch API](https://developers.openai.com/api/docs/guides/batch)
- [vLLM engine arguments](https://docs.vllm.ai/en/latest/configuration/engine_args/)
- [Istio retry settings](https://istio.io/latest/docs/reference/config/networking/virtual-service/)
- [SRE Workbook on burn rates](https://sre.google/workbook/alerting-on-slos/)

## Previous release — v2.2

| Finding | Slide | Revision |
|---|---|---|
| H1 | 41, 76 | Align the two-GPU namespace ceiling with one nominal GPU and one borrowed GPU. |
| H2 | 108 | Use the training request of one CPU and 1 GiB. Explain how to key or disable caching for mutable data. |
| H3 | 144 | Distinguish the direct marker write from durable atomic replacement and recovery checks. |
| H4 | 235 | Explain the required reviewer configuration outside the workflow. |
| H5 | 239 | Separate state boundaries from permissions on cloud resources. |
| H6 | 265 | Show drift routing first, service routing second and the null fallback. |
| H7 | 301 | Limit the lab guarantee to process memory and describe durable atomic submission. |
| H8 | 425 | Convert all bottlenecks to streams per GPU. With 25% headroom the example supports 22 cameras. |
| H9 | 459, 751 | Explain residual exposure, linkable tags and the timestamp exclusion. |
| H10 | 779–781 | Distinguish notification triggers, deadlines, existing impact assessment and automated decision duties, consultation proposals and the course transfer policy. |
| M1 | 34 | Distinguish readiness timeout recovery from gang placement on the pinned cluster. |
| M2 | 89 | Use measured goodput and unit cost to assess useful work. |
| M3 | 100, 105 | Distinguish Airflow 3.1.0 from 3.2 and 3.3 partition features. |
| M4 | 177 | Clarify SQLite read concurrency and write serialization. |
| M5 | 203 | Allow controlled, verified copies of weights. |
| M6 | 280 | Show the current Kyverno expression and namespace scope. |
| M7 | 350 | Separate KEDA scaling from telemetry export. |
| M8 | 356 | Explain the dynamic batching delay window. |
| M9 | 419–420 | Qualify zero-copy claims and identify Jetson surface arrays. |
| M10 | 531, 783 | Apply the approval threshold to refunds above SAR 100 by default. |
| M11 | 567 | Preserve registry ports and show optional Helm rendering and inventory limits. |
| M12 | 671 | Scope the text drift threshold to the reference population. |
| L1 | 23 | Identify the exact prerelease PyTorch build. |
| L2 | 65, 67 | Compute stall share using work plus pause as elapsed time. |
| L3 | 603 | Specify the independent, identically distributed 69-call approximation. |
| L4 | 608 | Distinguish a rise in service time from a loss of throughput. |
| L5 | 733 | Show missing-file handling and the limits of checking TODO markers. |

Additional synchronization covers the explicit FSDP2 mesh on slide 171 and the Terraform default and validation rule on slide 240.

## Selected references for instructors

- [Kueue readiness and requeuing](https://kueue.sigs.k8s.io/docs/concepts/all_or_nothing/)
- [Airflow 3.3 release overview](https://airflow.apache.org/blog/airflow-3.3.0/)
- [Kubeflow Pipelines caching](https://www.kubeflow.org/docs/components/pipelines/user-guides/core-functions/caching/)
- [GitHub deployment environments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments)
- [Terraform sensitive data](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)
- [SQLite concurrency](https://www.sqlite.org/wal.html)
- [KEDA Prometheus scaler](https://keda.sh/docs/2.20/scalers/prometheus/)
- [Evidently drift detection](https://docs.evidentlyai.com/metrics/explainer_drift)
- [Saudi data protection regulations](https://dgp.sdaia.gov.sa/wps/portal/pdp/knowledgecenter/details/PDPL2)

The legal slides are teaching summaries. Verify the enacted text and applicability with the data protection officer before using them for operational decisions.
