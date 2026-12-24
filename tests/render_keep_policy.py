#!/usr/bin/env python3
"""Render the chart with helm template and check which objects carry
helm.sh/resource-policy: keep (keepOnUninstall).

Usage: render_keep_policy.py [CHART_DIR]   (needs helm and PyYAML)
"""

import os
import subprocess
import sys
import tempfile

import yaml

CHART = sys.argv[1] if len(sys.argv) > 1 else "charts/belfry-operator"
KEEP = "helm.sh/resource-policy"

VALUES = {
    "AWX": {
        "enabled": True,
        "name": "awx",
        "annotations": {"example.com/owner": "me"},
        "spec": {"admin_user": "admin"},
        "postgres": {
            "enabled": True,
            "host": "db.example.com",
            "port": 5432,
            "dbName": "awx",
            "username": "awx",
            "password": "pw",
            "sslmode": "prefer",
            "type": "unmanaged",
        },
    },
    "customSecrets": {
        "enabled": True,
        "secretKey": {"enabled": True, "key": "abc"},
        "admin": {"enabled": True, "password": "pw"},
        "ingressTls": {"enabled": True, "key": "k", "certificate": "c"},
        "eePullCredentials": {
            "enabled": True,
            "url": "https://r.example.com",
            "username": "u",
            "password": "p",
        },
    },
}
# What cannot be recreated is kept, everything else the chart renders is not
MUST_KEEP = {
    ("AWX", "awx"),
    ("Secret", "awx-postgres-configuration"),
    ("Secret", "awx-secret-key"),
    ("Secret", "awx-admin-password"),
}


def render(values, *extra):
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as f:
        yaml.safe_dump(values, f)
    try:
        out = subprocess.run(
            [
                "helm",
                "template",
                "rel",
                CHART,
                "--namespace",
                "awx",
                "-f",
                f.name,
                *extra,
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        if out.returncode:
            sys.exit(out.stderr)
        out = out.stdout
    finally:
        os.unlink(f.name)
    docs = [d for d in yaml.safe_load_all(out) if d]
    return {(d["kind"], d["metadata"]["name"]): d for d in docs}


def annotations(obj):
    return obj["metadata"].get("annotations") or {}


def check(cond, message):
    if not cond:
        print(f"FAIL: {message}")
        sys.exit(1)
    print(f"ok: {message}")


# Default: keep the AWX resource, the secret key, the database and the admin password
objs = render(VALUES)
for key in MUST_KEEP:
    check(key in objs, f"{key} is rendered")
    check(
        annotations(objs[key]).get(KEEP) == "keep", f"{key} has {KEEP}: keep by default"
    )
kept = {k for k, o in objs.items() if KEEP in annotations(o)}
check(
    kept == MUST_KEEP,
    f"only the objects that cannot be recreated are kept (got {sorted(kept)})",
)
check(
    annotations(objs[("AWX", "awx")]).get("example.com/owner") == "me",
    "AWX.annotations are kept next to the policy",
)
check(
    ("Secret", "awx-ingress-tls") in objs
    and ("Secret", "awx-ee-pull-credentials") in objs,
    "the other secrets are rendered",
)

ARGO = "argocd.argoproj.io/sync-options"
argo = {
    k for k, o in objs.items() if annotations(o).get(ARGO) == "Prune=false,Delete=false"
}
check(argo == MUST_KEEP, "the same objects get the Argo CD sync options by default")
objs_off = render(VALUES, "--set", "protectInArgoCD=false")
check(
    all(ARGO not in annotations(o) for o in objs_off.values()),
    "protectInArgoCD=false renders no sync options",
)

# keepOnUninstall: false removes the policy and nothing else
objs = render(
    VALUES, "--set", "keepOnUninstall=false", "--set", "protectInArgoCD=false"
)
check(
    all(KEEP not in annotations(o) for o in objs.values()),
    "keepOnUninstall=false renders no resource policy",
)
check(
    annotations(objs[("AWX", "awx")]) == {"example.com/owner": "me"},
    "AWX.annotations stay with keepOnUninstall=false",
)

# Secrets that the user brings are not rendered, so nothing to keep there
values = {
    "AWX": {
        "enabled": True,
        "name": "awx",
        "spec": {
            "secret_key_secret": "mine",
            "admin_password_secret": "mine2",
            "postgres_configuration_secret": "mine3",
        },
        "postgres": {"enabled": False},
    }
}
objs = render(values)
check(
    set(objs) & {k for k in objs if k[0] == "Secret"} == set(),
    "no secrets are rendered when the user brings their own",
)
check(
    annotations(objs[("AWX", "awx")]).get(KEEP) == "keep",
    "AWX resource kept without chart secrets",
)

# AWX.enabled false renders none of them
objs = render({"AWX": {"enabled": False}})
check(("AWX", "awx") not in objs, "no AWX resource when AWX.enabled is false")
print("all checks passed")
