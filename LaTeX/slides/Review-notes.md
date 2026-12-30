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
