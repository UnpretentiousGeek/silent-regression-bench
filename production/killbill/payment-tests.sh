#!/usr/bin/env bash
# Trusted upstream and extracted controls only. Run on Linux amd64.
set -euo pipefail
tree=${1:?clean source tree}
cache=${2:?Maven cache directory}
image=maven@sha256:7bb84a451705605a47d24eb844d4d9ab03e33e131a507db76aafe25db3907f64
tar -C "$tree" --exclude=.git --exclude=target -cf - . |
    docker run --rm -i --network none --cap-drop ALL --user 65534:65534 \
    --security-opt no-new-privileges --memory 4g --cpus 4 -e HOME=/tmp \
    -v "$cache/repository:/cache:ro" --entrypoint bash "$image" -ec '
    set -o pipefail
    mkdir /tmp/work /tmp/repo
    cd /tmp/work
    tar -xf -
    exclude=("--exclude=*/0.24.22")
    if [[ ! -d invoice ]]; then
        exclude=("--exclude=*/killbill-internal-api/0.24.22"
                 "--exclude=*/killbill-util/0.24.22"
                 "--exclude=*/killbill-payment/0.24.22")
    fi
    tar -C /cache "${exclude[@]}" -cf - . | tar -C /tmp/repo -xf -
    mvn -o -Dmaven.repo.local=/tmp/repo -B -ntp -pl payment -am \
        -Dorg.killbill.billing.dbi.test.postgresql=true \
        "-Dtest=org.killbill.billing.payment.**.Test*,org.killbill.billing.payment.Test*" \
        -Dsurefire.failIfNoSpecifiedTests=false -DfailIfNoTests=false test
    grep -h "<testcase " payment/target/surefire-reports/TEST-*.xml |
        sed -E "s/ time=\\\"[^\\\"]*\\\"//g" | LC_ALL=C sort
    '
