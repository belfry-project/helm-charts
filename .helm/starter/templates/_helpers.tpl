{{/*
Generate the name of the postgres secret, expects AWX context passed in
*/}}
{{- define "postgres.secretName" -}}
{{ default (printf "%s-postgres-configuration" .Values.AWX.name) .Values.AWX.postgres.secretName }}
{{- end }}


{{/*
The "annotations:" block of an object that the chart keeps on helm uninstall
(and when it leaves the values): the helm.sh/resource-policy annotation when
keepOnUninstall is set, plus any other annotations. Renders nothing when there
are none.
Takes the root context, or a dict with "root" and the object's own "annotations".
*/}}
{{- define "keep.annotations" -}}
{{- $root := . -}}
{{- $annotations := dict -}}
{{- if and (kindIs "map" .) (hasKey . "root") -}}
{{- $root = .root -}}
{{- $annotations = deepCopy (.annotations | default dict) -}}
{{- end -}}
{{- if $root.Values.keepOnUninstall -}}
{{- $_ := set $annotations "helm.sh/resource-policy" "keep" -}}
{{- end -}}
{{- if $root.Values.protectInArgoCD -}}
{{- $_ := set $annotations "argocd.argoproj.io/sync-options" "Prune=false,Delete=false" -}}
{{- end -}}
{{- with $annotations -}}
annotations:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- end }}
