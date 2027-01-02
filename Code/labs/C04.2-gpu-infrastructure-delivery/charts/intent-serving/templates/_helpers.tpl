{{/* Tahakom MLOps course v6.7 */}}
{{- define "intent.fullname" -}}{{ .Release.Name }}-intent{{- end -}}

{{- define "intent.labels" -}}
app.kubernetes.io/name: intent-serving
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/component: model-server
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ .Chart.Name }}-{{ .Chart.Version }}
model.mlops/name: {{ .Values.model.name }}
model.mlops/version: {{ .Values.model.version | quote }}
{{- end -}}

{{- define "intent.selector" -}}
app.kubernetes.io/name: intent-serving
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}

{{- define "intent.image" -}}{{ .Values.image.repository }}@{{ .Values.image.digest }}{{- end -}}

{{- define "intent.podSpec" -}}
securityContext:
  runAsNonRoot: true
  runAsUser: 10001
  fsGroup: 10001
  seccompProfile: {type: RuntimeDefault}
initContainers:
  - name: fetch-model
    image: {{ include "intent.image" . }}
    command: ["python", "-m", "mlopslab.fetch_model", "--name", {{ .Values.model.name | quote }},
              "--version", {{ .Values.model.version | quote }}, "--out", "/models/model.onnx"]
    env:
      - {name: MLFLOW_TRACKING_URI, value: {{ .Values.mlflow.trackingUri | quote }}}
    securityContext: {allowPrivilegeEscalation: false, capabilities: {drop: [ALL]}, readOnlyRootFilesystem: true}
    volumeMounts:
      - {name: models, mountPath: /models}
      - {name: tmp, mountPath: /tmp}
containers:
  - name: server
    image: {{ include "intent.image" . }}
    imagePullPolicy: {{ .Values.image.pullPolicy }}
    command: ["uvicorn", "mlopslab.serve:app", "--host", "0.0.0.0", "--port", "8080", "--no-access-log"]
    ports:
      - {name: http, containerPort: 8080}
    env:
      - {name: MODEL_PATH, value: /models/model.onnx}
      - {name: MODEL_NAME, value: {{ .Values.model.name | quote }}}
      - {name: MODEL_VERSION, value: {{ .Values.model.version | quote }}}
      - {name: MAX_BATCH, value: {{ .Values.server.maxBatch | quote }}}
      - {name: MAX_WAIT_MS, value: {{ .Values.server.maxWaitMs | quote }}}
      - {name: MAX_QUEUE, value: {{ .Values.server.maxQueue | quote }}}
      - {name: DEFAULT_DEADLINE_MS, value: {{ .Values.server.defaultDeadlineMs | quote }}}
      - {name: INJECT_LATENCY_MS, value: {{ .Values.server.inject.latencyMs | quote }}}
      - {name: INJECT_LATENCY_FRACTION, value: {{ .Values.server.inject.latencyFraction | quote }}}
      - {name: INJECT_ERROR_RATE, value: {{ .Values.server.inject.errorRate | quote }}}
      - {name: INJECT_WRONG_RATE, value: {{ .Values.server.inject.wrongRate | quote }}}
      - {name: OTEL_SERVICE_NAME, value: intent-model}
    readinessProbe:
      httpGet: {path: /readyz, port: http}
      periodSeconds: 5
    livenessProbe:
      httpGet: {path: /healthz, port: http}
      periodSeconds: 10
      failureThreshold: 3
    resources: {{- toYaml .Values.resources | nindent 6 }}
    securityContext: {allowPrivilegeEscalation: false, capabilities: {drop: [ALL]}, readOnlyRootFilesystem: true}
    volumeMounts:
      - {name: models, mountPath: /models, readOnly: true}
      - {name: tmp, mountPath: /tmp}
volumes:
  - {name: models, emptyDir: {}}
  - {name: tmp, emptyDir: {}}
{{- end -}}
