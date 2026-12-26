{{/*
A value of a Secret as a quoted string: a number, true, null or text with # : { or quotes
stays the same text. An unset value stays empty.
*/}}
{{- define "secret.value" -}}
{{- if kindIs "invalid" . -}}""{{- else -}}{{ . | toString | quote }}{{- end -}}
{{- end }}

{{/*
The text of a user name, password, host or name for a Secret. Takes a list of the name of the
setting and its value. A number that is not a whole number or was read as a float (12345678 or 0123
in a values file reaches the template as 1.2345678e+07 or 83) and a boolean are not the text that
was typed: stop and say so. Quote the value, or use --set-string. A whole number from --set is fine.
*/}}
{{- define "secret.text" -}}
{{- $name := index . 0 -}}
{{- $value := index . 1 -}}
{{- if or (kindIs "float64" $value) (kindIs "bool" $value) -}}
{{- fail (printf "%s is written as a number or true/false in the values, which does not keep the text that was typed (for example 0123 or 12345678 are changed). Put the value in quotes in the values file (\"...\") or use --set-string." $name) -}}
{{- else if kindIs "invalid" $value -}}
{{- else -}}{{ $value | toString }}{{- end -}}
{{- end }}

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
