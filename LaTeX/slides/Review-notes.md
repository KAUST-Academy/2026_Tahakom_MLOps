# MLOps classroom slides v2.3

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
