"""Generate package-level CycloneDX inventory and attribution list."""

from importlib.metadata import distributions
import json
from pathlib import Path
import re


def normalize(s):
    return re.sub(r"[-_.]+", "-", s.lower())


items = {}


def add(kind, name, version, scope, license):
    purl = f"pkg:{kind}/{name.replace('@', '%40')}@{version}"
    row = items.setdefault(
        purl,
        dict(
            type="library",
            name=name,
            version=version,
            purl=purl,
            licenses=[{"license": {"name": license or "Review required"}}],
            properties=[],
        ),
    )
    row["properties"].append({"name": "apex:environment", "value": scope})


licenses = {}
for d in distributions():
    m = d.metadata
    lic = (
        m.get("License-Expression")
        or m.get("License")
        or next(
            (
                c.split(" :: ")[-1]
                for c in m.get_all("Classifier", [])
                if c.startswith("License ::")
            ),
            None,
        )
    )
    if lic:
        licenses[normalize(m["Name"]), d.version] = lic.strip().splitlines()[0][:100]
for suffix, scope in (("", "Windows"), ("-linux", "Linux")):
    for line in Path("requirements" + suffix + ".txt").read_text().splitlines():
        if "==" in line and not line.startswith("#"):
            n, v = line.strip().split("==")
            add("pypi", n, v, scope, licenses.get((normalize(n), v)))
for path, meta in json.loads(Path("web/package-lock.json").read_text())[
    "packages"
].items():
    if path:
        add(
            "npm",
            path.split("node_modules/")[-1],
            meta["version"],
            "web",
            meta.get("license"),
        )
Path("docs/sbom.json").write_text(
    json.dumps(
        dict(
            bomFormat="CycloneDX",
            specVersion="1.5",
            version=1,
            components=list(items.values()),
        ),
        indent=2,
    )
)
with open("docs/third-party.md", "w", encoding="utf8") as f:
    print(
        "# Dependency attribution register\n\nPackage metadata for locked Python and npm dependencies, including development and optional binaries. Original authors retain copyright. Check upstream license files, notices and source obligations before distribution. Metadata can be incomplete. Container base layers and external images require separate review. No third-party market data licensed for redistribution here.\n\n|Package|Version|Declared license or metadata|Environment|\n|---|---|---|---|",
        file=f,
    )
    for x in items.values():
        environments = ", ".join(p["value"] for p in x["properties"])
        print(
            f"|{x['name']}|{x['version']}|{x['licenses'][0]['license']['name']}|{environments}|",
            file=f,
        )
