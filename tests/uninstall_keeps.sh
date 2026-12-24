#!/bin/bash
# Install the chart with an AWX resource and the secrets it renders into the
# current cluster, then check what helm uninstall removes and keeps, and what a
# reinstall does with the kept objects. Needs helm 4 (install --take-ownership),
# kubectl and a cluster; the namespace is deleted at the end.
# Usage: tests/uninstall_keeps.sh [CHART_DIR]
set -euo pipefail
chart="${1:-charts/belfry-operator}"
ns=keep-test
values="$(mktemp)"
trap 'rm -f "$values"' EXIT

cat > "$values" <<YAML
AWX:
  enabled: true
  name: demo
  spec:
    # the operator does nothing with an idle instance
    idle_deployment: true
  postgres:
    enabled: true
    host: db.example.com
    port: 5432
    dbName: awx
    username: awx
    password: not-a-real-password
    sslmode: prefer
    type: unmanaged
customSecrets:
  enabled: true
  secretKey:
    enabled: true
    key: not-a-real-secret-key
  admin:
    enabled: true
    password: not-a-real-password
  ingressTls:
    enabled: true
    key: not-a-key
    certificate: not-a-cert
YAML

kept_secrets="demo-secret-key demo-postgres-configuration demo-admin-password"
fail() { echo "FAIL: $*" >&2; exit 1; }
exists() { kubectl -n "$ns" get "$@" > /dev/null 2>&1; }
wait_gone() {
  for _ in $(seq 60); do
    exists "$@" || return 0
    sleep 2
  done
  fail "$* still exists"
}

helm version --short
kubectl create namespace "$ns"

echo "== Install"
helm install belfry "$chart" -n "$ns" -f "$values"
uid="$(kubectl -n "$ns" get awx demo -o jsonpath='{.metadata.uid}')"
key="$(kubectl -n "$ns" get secret demo-secret-key -o jsonpath='{.data.secret_key}')"
for object in awx/demo $(printf 'secret/%s ' $kept_secrets); do
  policy="$(kubectl -n "$ns" get "$object" -o jsonpath='{.metadata.annotations.helm\.sh/resource-policy}')"
  [ "$policy" = keep ] || fail "$object has no keep policy"
done
exists secret demo-ingress-tls || fail "demo-ingress-tls is not installed"
# The operator replaces the managed-by label of the AWX resource when it
# reconciles it (set_self_labels). An idle instance is not reconciled that far.
kubectl -n "$ns" label awx demo app.kubernetes.io/managed-by=awx-operator --overwrite

echo "== helm uninstall keeps the AWX resource and the secrets that cannot be recreated"
helm uninstall belfry -n "$ns" --wait
exists awx demo || fail "the AWX resource was deleted"
for secret in $kept_secrets; do
  exists secret "$secret" || fail "secret $secret was deleted"
done
wait_gone secret demo-ingress-tls
wait_gone deployment awx-operator-controller-manager
[ "$(kubectl -n "$ns" get awx demo -o jsonpath='{.metadata.uid}')" = "$uid" ] || fail "the AWX resource was recreated"
[ "$(kubectl -n "$ns" get secret demo-secret-key -o jsonpath='{.data.secret_key}')" = "$key" ] || fail "the secret key changed"

echo "== A plain reinstall refuses the objects it does not own"
if helm install belfry2 "$chart" -n "$ns" -f "$values" 2> /tmp/reinstall.err; then
  fail "reinstall without --take-ownership succeeded"
fi
cat /tmp/reinstall.err
grep -q "cannot be imported" /tmp/reinstall.err || fail "unexpected error"

echo "== helm install --take-ownership --force-conflicts adopts them, under another release name"
helm install belfry2 "$chart" -n "$ns" -f "$values" --take-ownership --force-conflicts
[ "$(kubectl -n "$ns" get awx demo -o jsonpath='{.metadata.uid}')" = "$uid" ] || fail "the AWX resource was recreated"
[ "$(kubectl -n "$ns" get secret demo-secret-key -o jsonpath='{.data.secret_key}')" = "$key" ] || fail "the secret key changed"
helm get manifest belfry2 -n "$ns" | grep -q '^kind: AWX$' || fail "the release does not own the AWX resource"
release="$(kubectl -n "$ns" get awx demo -o jsonpath='{.metadata.annotations.meta\.helm\.sh/release-name}')"
[ "$release" = belfry2 ] || fail "AWX is owned by $release"

echo "== keepOnUninstall=false, applied before the uninstall, removes them"
helm upgrade belfry2 "$chart" -n "$ns" -f "$values" --set keepOnUninstall=false
for object in awx/demo $(printf 'secret/%s ' $kept_secrets); do
  policy="$(kubectl -n "$ns" get "$object" -o jsonpath='{.metadata.annotations.helm\.sh/resource-policy}')"
  [ -z "$policy" ] || fail "$object still has the policy $policy"
done
helm uninstall belfry2 -n "$ns" --wait
wait_gone awx demo
for secret in $kept_secrets; do
  wait_gone secret "$secret"
done

kubectl delete namespace "$ns" --wait=false
echo "all checks passed"
