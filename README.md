# Belfry Operator Helm Chart

This chart installs the [Belfry Operator](https://github.com/belfry-project/belfry-operator), which deploys and manages [Belfry](https://github.com/belfry-project/belfry) on Kubernetes, and optionally a Belfry instance.

It is a continuation of the [AWX Operator Helm chart](https://github.com/ansible-community/awx-operator-helm) by the Ansible community. The chart keeps the operator's resources: a Belfry instance is still an `AWX` resource in the `awx.ansible.com` API group, configured under the `AWX` key of the values.

**Coming from AWX 24.6.1? [Read what changes](https://belfry-project.github.io/docs/changes-since-awx/)**: what you gain, what works differently, what is missing, and what to do before you move.

AWX and Ansible are trademarks of Red Hat, Inc. Belfry is not affiliated with or endorsed by Red Hat, Inc.

## Communication

Questions, bugs and ideas go to the [issues of this repository](https://github.com/belfry-project/helm-charts/issues), or to [belfry-project/belfry-operator](https://github.com/belfry-project/belfry-operator/issues) for the operator itself.

## Code of Conduct

Please read and abide by the [Belfry Code of Conduct](https://github.com/belfry-project/.github/blob/main/CODE_OF_CONDUCT.md).

Report security vulnerabilities privately, as described in the [security policy](https://github.com/belfry-project/.github/blob/main/SECURITY.md), never in a public issue.

## Documentation

- The Belfry documentation is available at <https://belfry-project.github.io/>.
- The [docs](./docs) directory, based on the [AWX operator helm chart docsite](https://ansible.readthedocs.io/projects/awx-operator-helm/), has more information about installing, using and contributing.

## Getting Started

To configure your Belfry instance using this chart, create your own `yaml` values file. The name is up to personal preference since it will explicitly be passed into the helm chart. Helm will merge whatever values you specify in your file with the default `values.yaml`, overriding any settings you've changed while allowing you to fall back on defaults. Because of this functionality, `values.yaml` should not be edited directly.

In your values config, enable `AWX.enabled` and add `AWX.spec` values from the [operator documentation](https://belfry-project.github.io/docs/operator/). For production, read [Planning a production install](https://belfry-project.github.io/docs/operator/installation/production-planning.html) there first. Consult the docs below for additional functionality.

### Installing

Charts are published for operator releases as GitHub releases of this repository, with a Helm repository index at <https://belfry-project.github.io/helm-charts/>.

Example:

```bash
helm repo add belfry https://belfry-project.github.io/helm-charts/
helm install my-belfry-operator belfry/belfry-operator -n belfry --create-namespace -f myvalues.yaml
```

Argument breakdown:

* `-f` passes in the file with your custom values
* `-n` sets the namespace to be installed in
  * This value is accessed by `{{ $.Release.Namespace }}` in the templates
  * Acts as the default namespace for all unspecified resources
* `--create-namespace` specifies that helm should create the namespace before installing

To update an existing installation, use `helm upgrade` instead of `install`. The rest of the syntax remains the same.

### Caveats on upgrading existing installation

There is no support at this time for upgrading or deleting CRDs using Helm.  See [helm documentation](https://helm.sh/docs/chart_best_practices/custom_resource_definitions/#some-caveats-and-explanations) for additional detail.

When upgrading to releases with CRD changes use the following command to update the CRDs. `<VERSION>` is the release tag of the chart (and operator) you upgrade to, for example `1.3.1`:

```bash
kubectl apply --server-side -k github.com/belfry-project/belfry-operator/config/crd?ref=<VERSION>
```

If running above command results in an error like below:

```text
Apply failed with 1 conflict: conflict with "helm" using apiextensions.k8s.io/v1: .spec.versions
Please review the fields above--they currently have other managers. Here
are the ways you can resolve this warning:
* If you intend to manage all of these fields, please re-run the apply
  command with the `--force-conflicts` flag.
* If you do not intend to manage all of the fields, please edit your
  manifest to remove references to the fields that should keep their
  current managers.
* You may co-own fields by updating your manifest to match the existing
  value; in this case, you'll become the manager if the other manager(s)
  stop managing the field (remove it from their configuration).
See https://kubernetes.io/docs/reference/using-api/server-side-apply/#conflicts
```

Use `--force-conflicts` flag to resolve the conflict.

```bash
kubectl apply --server-side --force-conflicts -k github.com/belfry-project/belfry-operator/config/crd?ref=<VERSION>
```

## Uninstalling

With `AWX.enabled: true` the chart renders the `AWX` resource and, depending on the values, the secrets for the secret key (`customSecrets.secretKey`), the database (`AWX.postgres`) and the admin password (`customSecrets.admin`). Without the secret key, every credential stored in the database can never be decrypted again, so by default (`keepOnUninstall: true`) these objects get the annotation `helm.sh/resource-policy: keep`: `helm uninstall` removes the operator and everything else the chart renders, but leaves them in the cluster. Helm also keeps them when they leave the values.

After `helm uninstall` the instance keeps running, but nothing reconciles it any more until an operator is installed again.

Argo CD renders the chart with `helm template` and has no Helm release. It treats `helm.sh/resource-policy: keep` like `Delete=false` (the objects stay when the Application is deleted; per the Argo CD sync options documentation), but it still prunes them when they leave the manifests. So with `protectInArgoCD: true` (the default) the same objects also get `argocd.argoproj.io/sync-options: Prune=false,Delete=false`. Set it to `false` if you want Argo CD to prune them.

Secrets for TLS, certificate authorities, LDAP and pull credentials are not kept, because you can render them again from your values.

### Removing the instance on purpose

Delete the AWX resource (Kubernetes then garbage-collects the objects the operator created for it), then the secrets the chart kept, then the release:

```bash
kubectl -n <namespace> delete awx <name>
kubectl -n <namespace> delete secret <name>-secret-key <name>-postgres-configuration <name>-admin-password
helm uninstall <release> -n <namespace>
```

(The names are the defaults. Use the names from your values if you set `secretName` or `AWX.spec.*_secret`. Persistent volume claims of the instance, including the one of a managed database, are not deleted by the operator on every storage class: check `kubectl -n <namespace> get pvc`.)

Or let Helm do it: set `keepOnUninstall: false`, run `helm upgrade` with it (Helm reads the policy from the last release, so the upgrade has to come first) and then `helm uninstall`. That deletes the AWX resource and the secrets as well, including the secret key: keep a copy of the secret key and the database if you may need the data again.

### Installing again after an uninstall

The kept objects still belong to the old release. A plain `helm install` of the same chart fails with `exists and cannot be imported into the current release`, because the operator replaces the `app.kubernetes.io/managed-by` label of the AWX resource, and because a release with another name does not own them. With Helm 4, adopt them with `--take-ownership`, and `--force-conflicts` because the operator owns the `managed-by` label (server-side apply otherwise reports a conflict):

```bash
helm install <release> belfry/belfry-operator -n <namespace> -f myvalues.yaml --take-ownership --force-conflicts
```

The AWX resource and the secrets are kept as they are (same UID, same secret key); the new release takes them over. The values must describe the same objects as before: the same `AWX.name` and the same secret names. With Helm 3 (before 3.17) or if you cannot use the flag, set the owner by hand before the install, for every kept object:

```bash
kubectl -n <namespace> label --overwrite <kind>/<name> app.kubernetes.io/managed-by=Helm
kubectl -n <namespace> annotate --overwrite <kind>/<name> \
  meta.helm.sh/release-name=<release> meta.helm.sh/release-namespace=<namespace>
```

The operator can set the label on the AWX resource back before you install; if the install fails again, repeat both commands right before it. Do not delete the kept AWX resource to get around this: that is what the policy protects from.

## Releases

A chart is published for every Belfry release. When a GitHub release `X.Y.Z` (or a pre-release `X.Y.Z-rc.N`) is published in this repository, after belfry-operator was released with the same tag, the [Release workflow](.github/workflows/release.yml):

1. sets `version` and `appVersion` in `.helm/starter/Chart.yaml` to the release tag, so chart version `X.Y.Z` installs `ghcr.io/belfry-project/belfry-operator:X.Y.Z`;
2. generates the chart from belfry-operator at that tag (`make helm-chart-generate`), lints it and installs it into a kind cluster;
3. attaches `belfry-operator-X.Y.Z.tgz` to the GitHub release and adds it to the Helm repository index on the `gh-pages` branch with [chart-releaser](https://github.com/helm/chart-releaser), served at https://belfry-project.github.io/helm-charts/.

Running the workflow manually does a dry run: it builds and installs the chart from a belfry-operator branch with its `:release-test` image and keeps the package as a workflow artifact. The steps for a whole Belfry release are in `RELEASING.md` in [belfry-project/.github](https://github.com/belfry-project/.github).

### Versioning

The chart version is the Belfry release version. On `main`, `.helm/starter/Chart.yaml` stays at `version: 0.1.0` and `appVersion: main` (the operator's `main` branch and `:main` image); only the Release workflow sets real versions. Helm treats `-rc.N` versions as pre-releases: install them with `--devel` or an explicit `--version`.

## Custom Resource Configuration

The goal of adding helm configurations is to abstract out and simplify the creation of multi-resource configs. The `AWX.spec` field maps directly to the spec configs of the `AWX` resource that the operator provides, which are detailed in the [operator documentation](https://belfry-project.github.io/docs/operator/user-guide/spec-reference.html). Other sub-config can be added with the goal of simplifying more involved setups that require additional resources to be specified.

These sub-headers aim to be a more intuitive entrypoint into customizing your deployment, and are easier to manage in the long-term. By design, the helm templates will defer to the manually defined specs to avoid configuration conflicts. For example, if `AWX.spec.postgres_configuration_secret` is being used, the `AWX.postgres` settings will not be applied, even if enabled.

Configuring this field is optional, and additional `AWX` resources can be applied to the cluster once the helm chart is installed. In some cases, it may be advisable to install the AWX resource after chart installation to ensure that there is not a race condition with the CRD installation.

For details on configuration options, see the [AWX values section](#awx) below.

When `AWX.spec` has no `security_context_settings`, the chart sets this pod-level security context for the web and task pods: `runAsUser: 0`, `runAsGroup: 0`, `fsGroup: 0` and `fsGroupChangePolicy: OnRootMismatch`. To use a different one, set `AWX.spec.security_context_settings` (the sample below shows one). The operator documentation explains [which fields it accepts](https://belfry-project.github.io/docs/operator/user-guide/advanced-configuration/security-context.html).

> The helm chart is not responsible for implementing any of the functionality configured in the `AWX` resource. If you are seeing an issue where the `AWX` resource spec is not behaving as expected, raise an issue in the [belfry-operator](https://github.com/belfry-project/belfry-operator/issues) repository.

## Values Summary

### Operator Controller Spec
The configuration of the `awx-operator-controller-manager` `Deployment` resource can be overridden by the
`operator-controller` field. Any fields specified under this key will map directly onto the root hierarchy of the [Deployment](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/) configuration.

For example, to override the replicas of the controller deployment, use:

```yml
# values
operator-controller:
  spec:
    replicas: 4
```

Similarly, to add or override annotations:
```yml
# values
operator-controller:
  metadata:
    annotations:
      my-key: my-value
```

To override configurations for the Pod managed by the Deployment

```yml
operator-controller:
  spec:
    template:
      spec:
        securityContext:
          fsGroup: 2000

```

> Note that helm list merge semantics dictate that any list item you specify will *override* the underlying list instead of merging with it. Use the [container override](#operator-controller-container-configuration-override) field below to allow merging container configs

### Operator Controller Container Configuration override
A common use-case is the need to override configurations for individual containers. Because of the helm list override semantics mentioned previously, overriding pieces of a container spec would require re-specifying the *entire* `spec.template.spec.containers` list.

For convenience, the `operator-controller-containers` field can be used to specify container overrides that will be merged when the key of the container matches the `name` of the container in the original deployment spec. This field takes precedence over the `operator-controller` field if there are any conflicts.

The following sample values show overriding at the Deployment, Pod, and Container levels:

```yml
AWX:
  enabled: true
  # These configurations relate to awx pods created by the operator, *not* the controller pods themselves
  spec:
    security_context_settings:
      runAsNonRoot: true
      runAsUser: 1001
      seccompProfile:
        type: RuntimeDefault

operator-controller-containers:
  # entries are merged into the operator controller deployment spec for
  # the container with the same name at `spec.template.spec.containers`
  # example: override the environment variables of the main controller container
  # note that since `env` is a list, it will be an override instead of a merge
  # so any env var change requires re-specifying the whole list
  awx-manager:
    env:
    - name: ANSIBLE_GATHERING
      value: explicit
    - name: ANSIBLE_DEBUG_LOGS
      value: "true" # default was "false"
    - name: WATCH_NAMESPACE
      valueFrom:
        fieldRef:
          fieldPath: metadata.namespace


operator-controller:
  spec:
    # replicas is an example spec for the deployment
    replicas: 2
    # template drills down into the pod that will be manaeg
    template:
      spec:
        # This is a pod-level override, so it can be applied here
        # and not worry about container list semantics
        securityContext:
          fsGroup: 2000

```


> Currently, this field cannot be used to add additional containers to the operator controller deployment


### AWX

| Value | Description | Default |
|---|---|---|
| `keepOnUninstall` | Keep the AWX resource and the secret key, database and admin password secrets of this chart on `helm uninstall` and when they leave the values, see [Uninstalling](#uninstalling) | `true` |
| `protectInArgoCD` | Add the Argo CD sync options `Prune=false,Delete=false` to the same objects | `true` |
| `AWX.enabled` | Enable this AWX resource configuration | `false` |
| `AWX.name` | The name of the AWX resource and default prefix for other resources | `"awx"` |
| `AWX.annotations` | add annotations to the AWX resource | `{}` |
| `AWX.labels` | add labels to the AWX resource | `{}` |
| `AWX.spec` | specs to directly configure the AWX resource | `{}` |
| `AWX.postgres` | configurations for the external postgres secret | see below |


The `AWX.postgres` section simplifies the creation of the external postgres secret. If enabled, the configs provided will automatically be placed in a secret named `<AWX.name>-postgres-configuration` (or `AWX.postgres.secretName`) and linked to the `AWX` resource as `postgres_configuration_secret`.

| Value | Description | Default |
|---|---|---|
| `AWX.postgres.enabled` | Create the secret | `false` |
| `AWX.postgres.host` | Host name of the server | `Unset` |
| `AWX.postgres.port` | Port of the server | `5432` |
| `AWX.postgres.dbName` | Name of the database | `Unset` |
| `AWX.postgres.username` | User to connect as | `admin` |
| `AWX.postgres.password` | Password of the user | `Unset` |
| `AWX.postgres.sslmode` | `sslmode` of the connection | `prefer` |
| `AWX.postgres.target_session_attrs` | `target_session_attrs` of the connection | `any` |
| `AWX.postgres.type` | `unmanaged` for an external database, `managed` for a database that the operator deploys | `unmanaged` |
| `AWX.postgres.secretName` | Name of the secret | `<AWX.name>-postgres-configuration` |

`Unset` is a placeholder: set `host`, `dbName` and `password` when you enable this section. See [Database configuration](https://belfry-project.github.io/docs/operator/user-guide/database-configuration.html#external-postgresql-service) in the operator documentation for what the secret holds. For proper secret management, the `AWX.postgres.password` value, and any other sensitive values, can be passed in at the command line rather than specified in code. Use the `--set` argument with `helm install`. Supplying the password this way is not recommended for public-facing workloads, but may be helpful for initial PoC.

### extraDeploy

| Value | Description | Default |
|---|---|---|
| `extraDeploy` | array of additional resources to be deployed (supports YAML or literal "\|") | - |


The `extraDeploy` section allows the creation of additional Kubernetes resources. This simplifies setups requiring additional objects that are used by AWX, e.g. using `ExternalSecrets` to create Kubernetes secrets.

Resources are passed as an array, either as YAML or strings (literal "|"). The resources are passed through `tpl`, so templating is possible. Example:

```yaml
AWX:
  # enable use of awx-deploy template
  ...

  # configurations for external postgres instance
  postgres:
    enabled: false
    ...

extraDeploy:
  - |
    apiVersion: external-secrets.io/v1beta1
    kind: ExternalSecret
    metadata:
      name: {{ .Release.Name }}-postgres-secret-string-example
      namespace: {{ .Release.Namespace }}
      labels:
        app: {{ .Release.Name }}
    spec:
      secretStoreRef:
        name: vault
        kind: ClusterSecretStore
      refreshInterval: "1h"
      target:
        name: postgres-configuration-secret-string-example
        creationPolicy: "Owner"
        deletionPolicy: "Delete"
      dataFrom:
        - extract:
            key: awx/postgres-configuration-secret

  - apiVersion: external-secrets.io/v1beta1
    kind: ExternalSecret
    metadata:
      name: "{{ .Release.Name }}-postgres-secret-yaml-example"
      namespace: "{{ .Release.Namespace }}"
      labels:
        app: "{{ .Release.Name }}"
    spec:
      secretStoreRef:
        name: vault
        kind: ClusterSecretStore
      refreshInterval: "1h"
      target:
        name: postgres-configuration-secret-yaml-example
        creationPolicy: "Owner"
        deletionPolicy: "Delete"
      dataFrom:
        - extract:
            key: awx/postgres-configuration-secret
```

### customSecrets

| Value | Description | Default |
|---|---|---|
| `customSecrets.enabled` | Enable the secret resources configuration | `false` |
| `customSecrets.admin` | Configurations for the secret that contains the admin user password | - |
| `customSecrets.secretKey` | Configurations for the secret that contains the symmetric key for encryption | - |
| `customSecrets.ingressTls` | Configurations for the secret that contains the TLS information when `ingress_type=ingress` | - |
| `customSecrets.routeTls` |  Configurations for the secret that contains the TLS information when `ingress_type=route` (`route_tls_secret`) | - |
| `customSecrets.bundleCacert` | Configurations for the secret that contains the Certificate Authority | - |
| `customSecrets.eePullCredentials` | Configurations for the secret that contains the pull credentials for registered ees can be found | - |
| `customSecrets.cpPullCredentials` | Configurations for the secret that contains the image pull credentials for app and database containers | - |

Below the addition variables to customize the secret configuration.

#### Admin user password secret configuration

| Value | Description | Default |
|---|---|---|
| `customSecrets.admin.enabled` | If `true`, secret will be created | `false` |
| `customSecrets.admin.password` | Admin user password | - |
| `customSecrets.admin.secretName` | Name of secret for `admin_password_secret` | `<resourcename>-admin-password` |

#### Secret Key secret configuration

| Value | Description | Default |
|---|---|---|
| `customSecrets.secretKey.enabled` | If `true`, secret will be created | `false` |
| `customSecrets.secretKey.key` | Key is used to encrypt sensitive data in the database | - |
| `customSecrets.secretKey.secretName` | Name of secret for `secret_key_secret` | `<resourcename>-secret-key` |

#### Ingress TLS secret configuration

| Value | Description | Default |
|---|---|---|
| `customSecrets.ingressTls.enabled` | If `true`, secret will be created | `false` |
| `customSecrets.ingressTls.selfSignedCert` | If `true`, an self-signed TLS certificate for `AWX.spec.hostname` will be create by helm | `false` |
| `customSecrets.ingressTls.key` | Private key to use for TLS/SSL | - |
| `customSecrets.ingressTls.certificate` | Certificate to use for TLS/SSL | - |
| `customSecrets.ingressTls.secretName` | Name of secret for `ingress_tls_secret` | `<resourcename>-ingress-tls` |
| `customSecrets.ingressTls.labels` | Array of labels for the secret | - |

#### Route TLS secret configuration

| Value | Description | Default |
|---|---|---|
| `customSecrets.routeTls.enabled` | If `true`, secret will be created | `false` |
| `customSecrets.routeTls.key` | Private key to use for TLS/SSL | - |
| `customSecrets.routeTls.certificate` | Certificate to use for TLS/SSL | - |
| `customSecrets.routeTls.secretName` | Name of secret for `route_tls_secret` | `<resourcename>-route-tls` |

#### Certificate Authority secret configuration

| Value | Description | Default |
|---|---|---|
| `customSecrets.bundleCacert.enabled` | If `true`, secret will be created | `false` |
| `customSecrets.bundleCacert.crt` | Bundle of CA Root Certificates | - |
| `customSecrets.bundleCacert.secretName` | Name of secret for `bundle_cacert_secret` | `<resourcename>-custom-certs` |

#### Default EE pull secrets configuration

| Value | Description | Default |
|---|---|---|
| `customSecrets.eePullCredentials.enabled` | If `true`, secret will be created | `false` |
| `customSecrets.eePullCredentials.url` | Registry url | - |
| `customSecrets.eePullCredentials.username` | Username to connect as | - |
| `customSecrets.eePullCredentials.password` | Password to connect with | - |
| `customSecrets.eePullCredentials.sslVerify` | Whether verify ssl connection or not. | `true` |
| `customSecrets.eePullCredentials.secretName` | Name of secret for `ee_pull_credentials_secret` | `<resourcename>-ee-pull-credentials` |

#### Control Plane pull secrets configuration

| Value | Description | Default |
|---|---|---|
| `customSecrets.cpPullCredentials.enabled` | If `true`, secret will be created | `false` |
| `customSecrets.cpPullCredentials.dockerconfig` | Array of configurations for the Docker credentials that are used for accessing a registry | - |
| `customSecrets.cpPullCredentials.dockerconfig[].registry` | Server location for Docker registry | `https://index.docker.io/v1/` |
| `customSecrets.cpPullCredentials.dockerconfig[].username` | Username to connect as | - |
| `customSecrets.cpPullCredentials.dockerconfig[].password` | Password to connect with | - |
| `customSecrets.cpPullCredentials.secretName` |  Name of secret for `image_pull_secrets`| `<resourcename>-cp-pull-credentials` |

The values `customSecrets.ldapCacert` and `customSecrets.ldap` still exist in the chart, but do not use them: Belfry has no LDAP login.

The `customSecrets` section simplifies the creation of our custom secrets used during AWX deployment. Supplying the passwords this way is not recommended for public-facing workloads, but may be helpful for initial PoC.

If enabled, the configs provided will automatically used to create the respective secrets and linked at the CR spec level. For proper secret management, the sensitive values can be passed in at the command line rather than specified in code. Use the `--set` argument with `helm install`.

Example:

```yaml
AWX:
  # enable use of awx-deploy template
  ...

  # configurations for external postgres instance
  postgres:
    enabled: false
    ...

customSecrets:
  enabled: true
  admin:
    enabled: true
    password: mysuperlongpassword
    secretName: my-admin-password
  secretKey:
    enabled: true
    key: supersecuresecretkey
    secretName: my-awx-secret-key
  ingressTls:
    enabled: true
    selfSignedCert: true
    key: unset
    certificate: unset
  routeTls:
    enabled: false
    key: <contentoftheprivatekey>
    certificate: <contentofthepublickey>
  bundleCacert:
    enabled: false
    crt: <contentofmybundlecacrt>
  eePullCredentials:
    enabled: false
    url: unset
    username: unset
    password: unset
    sslVerify: true
    secretName: my-ee-pull-credentials
  cpPullCredentials:
    enabled: false
    dockerconfig:
      - registry: https://index.docker.io/v1/
        username: unset
        password: unset
    secretName: my-cp-pull-credentials
```

### customVolumes

#### Persistent Volume for databases postgres

| Value | Description | Default |
|---|---|---|
| `customVolumes.postgres.enabled` | Enable the PV resource configuration for the postgres databases | `false` |
| `customVolumes.postgres.hostPath` | Directory location on host | - |
| `customVolumes.postgres.size` | Size of the volume | `8Gi` |
| `customVolumes.postgres.accessModes` | Volume access mode | `ReadWriteOnce` |
| `customVolumes.postgres.storageClassName` | PersistentVolume storage class name for `postgres_storage_class` | `<resourcename>-postgres-volume` |

#### Persistent Volume for projects files

| Value | Description | Default |
|---|---|---|
| `customVolumes.projects.enabled` | Enable the PVC and PVC resources configuration for the projects files | `false` |
| `customVolumes.projects.hostPath` | Directory location on host | - |
| `customVolumes.projects.size` |  Size of the volume | `8Gi` |
| `customVolumes.projects.accessModes` | Volume access mode | `ReadWriteOnce` |
| `customVolumes.projects.storageClassName` | PersistentVolume storage class name | `<resourcename>-projects-volume` |

The `customVolumes` section simplifies the creation of Persistent Volumes used when you want to store your databases and projects files on the cluster's Node. Since their backends are `hostPath`, the size specified are just like a label and there is no actual capacity limitation.

You have to prepare directories for these volumes. For example:

```bash
sudo mkdir -p /data/postgres-18
sudo mkdir -p /data/projects
sudo chmod 755 /data/postgres-18
sudo chown 1000:0 /data/projects
```

Example:

```yaml
AWX:
  # enable use of awx-deploy template
  ...

  # configurations for external postgres instance
  postgres:
    enabled: false
    ...

customVolumes:
  postgres:
    enabled: true
    hostPath: /data/postgres-18
  projects:
    enabled: true
    hostPath: /data/projects
    size: 1Gi
```

### RBAC resources

This chart creates the required RBAC resources (ClusterRole, ClusterRoleBinding,
Role, RoleBinding) for the Belfry operator to work.

In case you are missing the necessary permissions to create those resources
yourself, you can disable their creation using the following settings:

```yaml
rbac:
  create: false
```

The chart will no longer create these resources. As they are required for the
proper operation of the operator, you need to make sure they are present. For
instance, have a user with administrative permissions install them in the
cluster for you.

## Contributing

### Adding abstracted sections

Where possible, defer to `AWX.spec` configs before applying the abstracted configs to avoid collision. This can be facilitated by the `(hasKey .spec what_i_will_abstract)` check.

### Building and Testing

The chart in `charts/belfry-operator` is generated, not written by hand, and is committed so that changes to it are visible in reviews. To regenerate it, run:

```bash
make helm-chart-generate
```

This clones belfry-operator (the `appVersion` from `.helm/starter/Chart.yaml`, so `main`; another branch or tag with `OPERATOR_REF=<ref>`) with `clone-awx-operator.py`, renders its kustomize manifests with the operator image `ghcr.io/belfry-project/belfry-operator:<appVersion>`, slices them into templates and CRDs, and adds the files from `.helm/starter`. kustomize, helm, yq and kubectl-slice are downloaded into `bin/` if they are not installed.

The CRDs, the RBAC and the operator Deployment in the chart come from belfry-operator (the directories `config`, `roles`, `playbooks` and `vendor`); the other files come from `.helm/starter`. Never edit `charts/belfry-operator` by hand: change `.helm/starter`, the Makefile, or belfry-operator itself, regenerate the chart and commit both. On pull requests, CI checks that the committed chart matches `make helm-chart-generate`, runs `helm lint` and kubeval, installs the chart into a kind cluster, and tests a `helm upgrade` from awx-operator-helm 2.19.1. To try it locally:

```bash
helm lint charts/belfry-operator
helm install belfry-operator charts/belfry-operator --namespace awx --create-namespace
```
