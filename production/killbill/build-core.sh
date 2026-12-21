#!/usr/bin/env bash
# Build the editable core offline. Keep the release host out of the source tree.
set -euo pipefail
tree=${1:?core export}
cache=${2:?absolute Maven cache directory}
out=${3:?new directory for jars}
image=maven@sha256:7bb84a451705605a47d24eb844d4d9ab03e33e131a507db76aafe25db3907f64
mkdir -- "$out"
tar -C "$tree" --exclude=target -cf - pom.xml api util payment spotbugs-exclude.xml |
    docker run --rm -i --network none --user 65534:65534 --cap-drop ALL \
    --security-opt no-new-privileges --memory 4g --cpus 4 -e HOME=/tmp \
    -v "$cache/repository:/cache:ro" --entrypoint bash "$image" -ec '
    set -o pipefail
    mkdir /tmp/work /tmp/repo
    cd /tmp/work
    tar -xf -
    tar -C /cache --exclude="*/killbill-internal-api/0.24.22" \
        --exclude="*/killbill-util/0.24.22" --exclude="*/killbill-payment/0.24.22" \
        -cf - . | tar -C /tmp/repo -xf -
    mvn -B -ntp -o -Dmaven.repo.local=/tmp/repo -DskipTests package >&2
    tar -cf - api/target/killbill-internal-api-0.24.22.jar \
        util/target/killbill-util-0.24.22.jar payment/target/killbill-payment-0.24.22.jar
    ' | tar -C "$out" --strip-components=2 -xf -
(cd "$out" && sha256sum *.jar > SHA256SUMS)
