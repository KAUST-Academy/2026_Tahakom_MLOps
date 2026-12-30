# MLOps classroom slides v2.2

Source snapshot: KAUST-Academy/2026_Tahakom_MLOps, slides-fix, commit 689be4ac31937b7bcb14dad4a4859e5096ec89bb. The combined entry point is main.tex. The repository code remains unchanged. Code-examples.csv maps the 86 file-backed excerpts, including the Terraform example on slide 240, to the snapshot. Examples omit unrelated lines and some comments. The repository files are the runnable versions.

## Changes by review finding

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
