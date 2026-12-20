{{/* Präfix aller Objektnamen, z. B. "threatlake" -> threatlake-postgres */}}
{{- define "threatlake.fullname" -}}
{{- if contains .Chart.Name .Release.Name -}}
{{- .Release.Name | trunc 40 | trimSuffix "-" -}}
{{- else -}}
{{- printf "%s-%s" .Release.Name .Chart.Name | trunc 40 | trimSuffix "-" -}}
{{- end -}}
{{- end -}}

{{/* Name eines Bausteins: (include "threatlake.name" (list $ "postgres")) */}}
{{- define "threatlake.name" -}}
{{- printf "%s-%s" (include "threatlake.fullname" (index . 0)) (index . 1) -}}
{{- end -}}

{{/* Labels zum Auswählen der Pods eines Bausteins */}}
{{- define "threatlake.selectorLabels" -}}
app.kubernetes.io/name: {{ index . 1 }}
app.kubernetes.io/instance: {{ (index . 0).Release.Name }}
{{- end -}}

{{/* Alle Labels: Auswahl-Labels plus part-of, component und Chart-Version.
     Optionales drittes Element: abweichende Komponente, z. B. (list $ "lake-init" "collector") */}}
{{- define "threatlake.labels" -}}
{{ include "threatlake.selectorLabels" . }}
app.kubernetes.io/component: {{ if gt (len .) 2 }}{{ index . 2 }}{{ else }}{{ index . 1 }}{{ end }}
app.kubernetes.io/part-of: threatlake
app.kubernetes.io/managed-by: {{ (index . 0).Release.Service }}
helm.sh/chart: {{ printf "%s-%s" (index . 0).Chart.Name (index . 0).Chart.Version | replace "+" "_" }}
{{- end -}}

{{/* Name des Secrets mit allen Geheimnissen */}}
{{- define "threatlake.secretName" -}}
{{- default (include "threatlake.name" (list . "secrets")) .Values.secrets.existingSecret -}}
{{- end -}}

{{/* Ein Wert aus dem Secret als Umgebungsvariable: (include "threatlake.secretEnv" (list $ "ENV_NAME" "KEY")) */}}
{{- define "threatlake.secretEnv" -}}
- name: {{ index . 1 }}
  valueFrom:
    secretKeyRef:
      name: {{ include "threatlake.secretName" (index . 0) }}
      key: {{ index . 2 }}
{{- end -}}

{{- define "threatlake.storageClass" -}}
{{- with .Values.storageClass }}
storageClassName: {{ . | quote }}
{{- end }}
{{- end -}}

{{/* Sicherheitskontext für Container ohne root und ohne Capabilities */}}
{{- define "threatlake.containerSecurity" -}}
allowPrivilegeEscalation: false
capabilities:
  drop: [ALL]
{{- end -}}

{{- define "threatlake.imagePullSecrets" -}}
{{- with .Values.image.pullSecrets }}
imagePullSecrets:
{{- range . }}
  - name: {{ . }}
{{- end }}
{{- end }}
{{- end -}}

{{/* Umgebung für alle Collector-Pods (CronJobs und Lake-Einrichtung) */}}
{{- define "threatlake.collectorEnv" -}}
{{- $ := . -}}
{{ include "threatlake.secretEnv" (list $ "POSTGRES_PASSWORD" "POSTGRES_PASSWORD") }}
{{ include "threatlake.secretEnv" (list $ "S3_ACCESS_KEY" "S3_ACCESS_KEY") }}
{{ include "threatlake.secretEnv" (list $ "S3_SECRET_KEY" "S3_SECRET_KEY") }}
{{ include "threatlake.secretEnv" (list $ "OPENSEARCH_PASSWORD" "OPENSEARCH_PASSWORD") }}
{{ include "threatlake.secretEnv" (list $ "NVD_API_KEY" "NVD_API_KEY") }}
{{ include "threatlake.secretEnv" (list $ "ABUSECH_AUTH_KEY" "ABUSECH_AUTH_KEY") }}
- name: DATABASE_URL
  value: "postgresql://threatlake:$(POSTGRES_PASSWORD)@{{ include "threatlake.name" (list $ "postgres") }}:5432/threatlake"
- name: LAKE_ENABLED
  value: "true"
- name: LAKE_CATALOG_URL
  value: "http://{{ include "threatlake.name" (list $ "lakekeeper") }}:8181/catalog"
- name: LAKE_MANAGEMENT_URL
  value: "http://{{ include "threatlake.name" (list $ "lakekeeper") }}:8181/management"
- name: S3_ENDPOINT
  value: "http://{{ include "threatlake.name" (list $ "seaweedfs") }}:8333"
- name: S3_INTERNAL_ENDPOINT
  value: "http://{{ include "threatlake.name" (list $ "seaweedfs") }}:8333"
- name: TRINO_URL
  value: "http://{{ include "threatlake.name" (list $ "trino") }}:8080"
- name: OPENSEARCH_URL
  value: "https://{{ include "threatlake.name" (list $ "opensearch") }}:9200"
{{- with $.Values.collectors.kevUrl }}
- name: KEV_URL
  value: {{ . | quote }}
{{- end }}
# Bibliotheken legen Caches im Home-Verzeichnis an; das Dateisystem ist sonst schreibgeschützt
- name: HOME
  value: /tmp
{{- end -}}

{{/* Pod-Spezifikation eines Collector-Laufs: (include "threatlake.collectorPod" (list $ args)) */}}
{{- define "threatlake.collectorPod" -}}
{{- $ := index . 0 -}}
restartPolicy: Never
{{- include "threatlake.imagePullSecrets" $ }}
securityContext:
  runAsNonRoot: true
  runAsUser: 10001
  runAsGroup: 10001
  seccompProfile: { type: RuntimeDefault }
containers:
  - name: collector
    image: "{{ $.Values.image.collectors }}:{{ $.Values.image.tag }}"
    imagePullPolicy: {{ $.Values.image.pullPolicy }}
    args: {{ toJson (index . 1) }}
    env:
      {{- include "threatlake.collectorEnv" $ | nindent 6 }}
    resources:
      {{- toYaml $.Values.collectors.resources | nindent 6 }}
    securityContext:
      {{- include "threatlake.containerSecurity" $ | nindent 6 }}
      readOnlyRootFilesystem: true
    volumeMounts:
      - { name: tmp, mountPath: /tmp }
volumes:
  - name: tmp
    emptyDir: {}
{{- end -}}

{{/* Einmal erzeugte Geheimnisse bleiben bei jedem Upgrade gleich: (list $alteDaten "KEY" neuerWert) */}}
{{- define "threatlake.keep" -}}
{{- $old := index . 0 -}}{{- $key := index . 1 -}}{{- $new := index . 2 -}}
{{- if hasKey $old $key }}{{ index $old $key }}{{ else }}{{ $new | b64enc }}{{ end -}}
{{- end -}}

{{/* Umgebung für Lakekeeper (Migration und Dienst) */}}
{{- define "threatlake.lakekeeperEnv" -}}
{{- $pg := include "threatlake.name" (list . "postgres") -}}
{{ include "threatlake.secretEnv" (list . "POSTGRES_PASSWORD" "POSTGRES_PASSWORD") }}
{{ include "threatlake.secretEnv" (list . "LAKEKEEPER__PG_ENCRYPTION_KEY" "LAKEKEEPER_ENCRYPTION_KEY") }}
- name: LAKEKEEPER__PG_DATABASE_URL_READ
  value: "postgresql://threatlake:$(POSTGRES_PASSWORD)@{{ $pg }}:5432/lakekeeper"
- name: LAKEKEEPER__PG_DATABASE_URL_WRITE
  value: "postgresql://threatlake:$(POSTGRES_PASSWORD)@{{ $pg }}:5432/lakekeeper"
{{- end -}}
