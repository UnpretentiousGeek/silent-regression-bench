#!/bin/sh
# Build the offline image that agents work in and submissions run in.
# Needs the network once, for the two base images and the pinned libraries.
#   sh production/image.sh PYTHON_WITH_PYTEST
set -eu
cd "$(dirname "$0")/engine"
python=${1:-python3}
maven=maven@sha256:6fdc855a6ed81d288ca7ca37ac6ff5e9308b612485c0801d70b25a858c83d237
base=python@sha256:83a3d520b9b3bb2e3e81f8fec33f263e4f51c64f08673e16aba0830a2d4a5a4b
if [ ! -d lib ]; then
    mkdir lib.new
    docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -e MAVEN_CONFIG=/tmp/.m2 \
        -v "$PWD/pom.xml:/build/pom.xml:ro" -v "$PWD/lib.new:/build/lib" -w /build "$maven" \
        mvn -q -B -Dmaven.repo.local=/tmp/repository -Dcheck.skip-all=true dependency:copy-dependencies \
        -DincludeScope=runtime -DoutputDirectory=/build/lib -Dmdep.useBaseVersion=true
    mv lib.new lib
fi
context=$(mktemp -d)
trap 'rm -rf "$context"' EXIT
cp -r lib "$context/lib"
"$python" - "$context/tools" <<'PY'
import shutil, sys
from importlib.util import find_spec
from pathlib import Path
for name in ("pytest", "_pytest", "packaging", "pluggy", "iniconfig", "pygments", "py"):
    path = Path(find_spec(name).origin)
    target = Path(sys.argv[1])
    target.mkdir(exist_ok=True)
    if path.name == "__init__.py":
        shutil.copytree(path.parent, target / name, ignore=shutil.ignore_patterns("__pycache__"))
    else:
        shutil.copy2(path, target)
PY
cat > "$context/Dockerfile" <<EOF
FROM $base
COPY --from=$maven /opt/java/openjdk /opt/java
COPY lib /opt/lib
COPY tools /opt/tools
ENV PATH=/opt/java/bin:/usr/local/bin:/usr/bin:/bin JAVA_HOME=/opt/java PYTHONPATH=/opt/tools PYTHONDONTWRITEBYTECODE=1
EOF
docker build -q --network=none -t srb-killbill:0.25.4 "$context"
