#!/usr/bin/env bash
# Verify trusted local exports against the original commit, including test resources.
set -euo pipefail
src=${1:?Kill Bill checkout}
lab=$(mktemp -d)
here=$(cd "$(dirname "$0")" && pwd)
pin=4f3fa45dbb044ed5d65cccebb0beadbc5d1b2899
mkdir "$lab/original"
git -C "$src" archive "$pin" | tar -xf - -C "$lab/original"
for variant in source core; do
    bash "$here/extract.sh" "$src" "$lab/$variant" "$variant"
    if bash "$here/extract.sh" "$src" "$lab/$variant" "$variant" 2>/dev/null; then
        echo "Existing destination accepted" >&2
        exit 1
    fi
done
python3 - "$lab" <<'PY'
import filecmp
import sys
from pathlib import Path
from xml.etree import ElementTree

lab = Path(sys.argv[1])
original = lab / "original"
modules = {}
for pom in original.glob("*/pom.xml"):
    root = ElementTree.parse(pom)
    modules[root.findtext("{*}artifactId")] = (pom.parent.name, root)

for variant in ("source", "core"):
    pending = ["killbill-payment"]
    expected = set()
    while pending:
        name, root = modules[pending.pop()]
        if name in expected:
            continue
        expected.add(name)
        for dep in root.findall("{*}dependencies/{*}dependency"):
            artifact = dep.findtext("{*}artifactId")
            if artifact in modules and (variant == "source" or dep.findtext("{*}scope") != "test"):
                pending.append(artifact)
    tree = lab / variant
    actual = set(ElementTree.parse(tree / "pom.xml").findall("{*}modules/{*}module"))
    assert {node.text for node in actual} == expected
    assert {p.name for p in tree.iterdir()} == expected | {
        "LICENSE", "ORIGIN.txt", "pom.xml", "spotbugs-exclude.xml"
    }
    for name in expected | {"LICENSE", "spotbugs-exclude.xml"}:
        paths = [original / name]
        while paths:
            path = paths.pop()
            copy = tree / path.relative_to(original)
            if path.is_dir():
                assert {p.name for p in path.iterdir()} == {p.name for p in copy.iterdir()}
                paths.extend(path.iterdir())
            elif not filecmp.cmp(path, copy, shallow=False):
                raise ValueError(copy)
    print(variant, sorted(expected))
PY
echo "Verified trees in $lab"
