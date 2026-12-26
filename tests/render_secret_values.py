#!/usr/bin/env python3
"""Render the chart with helm template and check that every value that ends up in a Secret comes
out as the same text, whatever it holds: a number, true, null, or text with # : { " ' and so on.

Usage: render_secret_values.py [CHART_DIR]   (needs helm and PyYAML)
"""

import base64
import json
import os
import subprocess
import sys
import tempfile

import yaml

CHART = sys.argv[1] if len(sys.argv) > 1 else "charts/belfry-operator"
HELM = os.environ.get("HELM", "helm")

TEXTS = [
    "simple", "p@ss: word", "#start", "has # hash", "it's", '"dq"', "'sq'", "{brace", "}", "[br", "]", "*star", "&amp", "!bang", "%pct",
    "@at", "`bt", "true", "false", "null", "123", "0123", "1e3", "0x1f", "~", "yes", "no", "on", "-", "- dash", "? q", ": colon", "a: b",
    " lead", "trail ", "a\\b", "multi\nline", "line\n", "päss 日本", "{{ .Values.x }}", "$(id)", "p'a\"s$s;x`id`\\ y:z#é", "a,b", "= eq",
    "<tag>", "|", ">", "---", "...", "2024-01-01", "1.0", ".5", "+1", "0o17", "NaN", "Inf",
]
# what a number or a boolean in a values file or --set becomes in a Secret
OTHERS = [(5432, "5432"), (0, "0"), (True, "true"), (False, "false"), (1.5, "1.5")]


def render(values, *args, raw=None):
    """raw: (a string of the values, a YAML text) puts that text, unquoted, in the place of the string."""
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as f:
        text = json.dumps(values)  # JSON is YAML, and keeps every string a string
        if raw:
            text = text.replace(json.dumps(raw[0]), raw[1])
        f.write(text)
    try:
        p = subprocess.run([HELM, "template", "r", CHART, "--namespace", "ns", "-f", f.name, *args], capture_output=True, text=True)
    finally:
        os.unlink(f.name)
    if p.returncode:
        return None, " ".join(p.stderr.split())[:500]
    try:
        return [d for d in yaml.safe_load_all(p.stdout) if d], None
    except yaml.YAMLError as e:
        return None, "the output is not YAML: " + str(e).splitlines()[0]


def secret(docs, name):
    for d in docs:
        if d.get("kind") == "Secret" and d["metadata"]["name"] == name:
            return d
    return None


def value_of(sec, key):
    if key in (sec.get("stringData") or {}):
        return sec["stringData"][key]
    return base64.b64decode(sec["data"][key]).decode()


POSTGRES = {"enabled": True, "host": "db.example.com", "port": 5432, "dbName": "awx", "username": "awx", "password": "pw",
            "sslmode": "prefer", "type": "unmanaged", "target_session_attrs": "any"}
BASE = {
    "AWX": {"enabled": True, "name": "awx", "spec": {"admin_user": "admin"}, "postgres": POSTGRES},
    "customSecrets": {
        "enabled": True,
        "secretKey": {"enabled": True, "key": "abc"},
        "admin": {"enabled": True, "password": "pw"},
        "ldap": {"enabled": True, "password": "pw"},
        "routeTls": {"enabled": True, "key": "k", "certificate": "c"},
        "ingressTls": {"enabled": True, "key": "k", "certificate": "c"},
        "ldapCacert": {"enabled": True, "crt": "c"},
        "bundleCacert": {"enabled": True, "crt": "c"},
        "eePullCredentials": {"enabled": True, "url": "https://r.example.com", "username": "u", "password": "p"},
    },
}
# (path in the values, Secret, key in the Secret)
FIELDS = [
    (("AWX", "postgres", "host"), "awx-postgres-configuration", "host"),
    (("AWX", "postgres", "port"), "awx-postgres-configuration", "port"),
    (("AWX", "postgres", "dbName"), "awx-postgres-configuration", "database"),
    (("AWX", "postgres", "username"), "awx-postgres-configuration", "username"),
    (("AWX", "postgres", "password"), "awx-postgres-configuration", "password"),
    (("AWX", "postgres", "sslmode"), "awx-postgres-configuration", "sslmode"),
    (("AWX", "postgres", "type"), "awx-postgres-configuration", "type"),
    (("AWX", "postgres", "target_session_attrs"), "awx-postgres-configuration", "target_session_attrs"),
    (("customSecrets", "secretKey", "key"), "awx-secret-key", "secret_key"),
    (("customSecrets", "admin", "password"), "awx-admin-password", "password"),
    (("customSecrets", "ldap", "password"), "awx-ldap-password", "ldap-password"),
    (("customSecrets", "routeTls", "key"), "awx-route-tls", "tls.key"),
    (("customSecrets", "routeTls", "certificate"), "awx-route-tls", "tls.crt"),
    (("customSecrets", "ingressTls", "key"), "awx-ingress-tls", "tls.key"),
    (("customSecrets", "ingressTls", "certificate"), "awx-ingress-tls", "tls.crt"),
    (("customSecrets", "ldapCacert", "crt"), "awx-custom-certs", "ldap-ca.crt"),
    (("customSecrets", "bundleCacert", "crt"), "awx-custom-certs", "bundle-ca.crt"),
    (("customSecrets", "eePullCredentials", "url"), "awx-ee-pull-credentials", "url"),
    (("customSecrets", "eePullCredentials", "username"), "awx-ee-pull-credentials", "username"),
    (("customSecrets", "eePullCredentials", "password"), "awx-ee-pull-credentials", "password"),
]


def is_strong(path):
    """A user name, password, host or database name: a number or boolean in a values file is refused (checked below)."""
    return path[-1] in ("host", "dbName", "username", "password", "url") or path[-2:] == ("secretKey", "key")


def with_value(path, value):
    values = json.loads(json.dumps(BASE))
    node = values
    for part in path[:-1]:
        node = node[part]
    node[path[-1]] = value
    return values


def main():
    failures = []
    checked = 0
    for path, name, key in FIELDS:
        for given, expected in [(t, t) for t in TEXTS] + OTHERS:
            if given is None:
                continue
            if not isinstance(given, str) and is_strong(path):
                continue
            if path[-1] == "target_session_attrs" and given in (0, False):
                continue  # an empty value means the default, any
            checked += 1
            docs, error = render(with_value(path, given))
            label = "%s = %r" % (".".join(path), given)
            if error:
                failures.append("%s: %s" % (label, error))
                continue
            sec = secret(docs, name)
            if sec is None:
                failures.append("%s: Secret %s is not rendered" % (label, name))
                continue
            got = value_of(sec, key)
            if got != expected:
                failures.append("%s: the Secret holds %r" % (label, got))
    # a user name, password, host or name written without quotes in a values file is a float64 or a boolean:
    # the text that was typed is lost, so the rendering stops and says to use quotes. --set gives a whole number (right as it is)
    strong = [f for f in FIELDS if is_strong(f[0])]
    for path, name, key in strong:
        label = ".".join(path)
        for literal in ("12345678", "0123", "1.10", "true", "5432"):
            checked += 1
            docs, error = render(with_value(path, "@@RAW@@"), raw=("@@RAW@@", literal))
            if error is None or "quotes" not in error or label not in error:
                failures.append("%s = %s in a values file should stop with a message about quotes: %r" % (label, literal, error))
        checked += 1
        docs, error = render(with_value(path, "x"), "--set", "%s=12345678" % label)
        if error or value_of(secret(docs, name), key) != "12345678":
            failures.append("%s --set 12345678: %r" % (label, error))
        for text in TEXTS:
            if any(c in text for c in ",\\{}[]\n="):
                continue
            checked += 1
            docs, error = render(with_value(path, "x"), "--set-string", "%s=%s" % (label, text))
            if error or value_of(secret(docs, name), key) != text:
                failures.append("%s --set-string %r: %r" % (label, text, error))
    # the port is a number and stays one
    for args in ((), ("--set", "AWX.postgres.port=5432"), ("--set-string", "AWX.postgres.port=5432")):
        checked += 1
        docs, error = render(BASE, *args)
        if error or value_of(secret(docs, "awx-postgres-configuration"), "port") != "5432":
            failures.append("port 5432 %s: %r" % (args, error))
    # the pull credentials of the control plane are a JSON file made from several values
    for given in TEXTS:
        checked += 1
        values = json.loads(json.dumps(BASE))
        values["customSecrets"]["cpPullCredentials"] = {
            "enabled": True, "dockerconfig": [{"registry": "r.example.com", "username": given, "password": given, "email": given}]}
        docs, error = render(values)
        label = "cpPullCredentials = %r" % (given,)
        if error:
            failures.append("%s: %s" % (label, error))
            continue
        try:
            auths = json.loads(value_of(secret(docs, "awx-cp-pull-credentials"), ".dockerconfigjson"))["auths"]["r.example.com"]
        except ValueError as e:
            failures.append("%s: the dockerconfigjson is not JSON (%s)" % (label, e))
            continue
        if (auths["username"], auths["password"], auths["email"]) != (given, given, given):
            failures.append("%s: the dockerconfigjson holds %r" % (label, auths))
        if base64.b64decode(auths["auth"]).decode() != "%s:%s" % (given, given):
            failures.append("%s: auth is wrong" % label)
    for field in ("username", "password"):
        checked += 1
        values = json.loads(json.dumps(BASE))
        values["customSecrets"]["cpPullCredentials"] = {"enabled": True, "dockerconfig": [{"username": "u", "password": "p"}]}
        values["customSecrets"]["cpPullCredentials"]["dockerconfig"][0][field] = "@@RAW@@"
        docs, error = render(values, raw=("@@RAW@@", "12345678"))
        if error is None or "quotes" not in error:
            failures.append("cpPullCredentials %s = 12345678 in a values file should stop: %r" % (field, error))
    print("%d cases, %d wrong" % (checked, len(failures)))
    for line in failures[:40]:
        print("  " + line)
    if len(failures) > 40:
        print("  ... and %d more" % (len(failures) - 40))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
