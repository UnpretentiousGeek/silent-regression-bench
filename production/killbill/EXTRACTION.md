# Reproducing the payment extraction

Use Linux amd64 with Docker, Bash, Git, GNU tar and sed, and Python 3.
Run from this directory. Keep the output outside the benchmark checkout.
The existing WSL checkout and warm cache can be reused if the source is clean,
the revision matches and the cache comes from the same trusted build.

```bash
set -eo pipefail
lab=$(mktemp -d)
git clone --depth 1 --branch killbill-0.24.22 https://github.com/killbill/killbill.git "$lab/src"
bash verify-extraction.sh "$lab/src"
bash extract.sh "$lab/src" "$lab/source" source
bash extract.sh "$lab/src" "$lab/core" core
```

The exporter requires commit `4f3fa45dbb044ed5d65cccebb0beadbc5d1b2899`.
It reads committed files only, keeps LICENSE and the original source headers,
marks the module list change in the root POM and refuses existing destinations.
The source variant contains the full payment test reactor. The core variant
keeps api, util and payment editable and needs installed supporting test JARs.
The verifier independently walks the pinned POM dependencies, checks the two
module sets and compares every retained module with the upstream archive.

### Preparing a new cache

Only the trusted setup needs network access. Install the upstream dependencies
including test JARs, then warm Surefire with a provider test. Use a dedicated
cache with no credentials. Skip this section for an already prepared cache.

```bash
image=maven@sha256:7bb84a451705605a47d24eb844d4d9ab03e33e131a507db76aafe25db3907f64
mkdir "$lab/cache"
git -C "$lab/src" archive HEAD | docker run --rm -i -w /work \
    -v "$lab/cache:/root/.m2" "$image" bash -ec '
    tar xf -
    mvn -B -ntp -pl payment -am -DskipTests install
    mvn -B -ntp -pl payment -am -Dtest=TestExternalPaymentProviderPlugin \
        -Dsurefire.failIfNoSpecifiedTests=false -DfailIfNoTests=false test
    '
```

### Comparing the trees

```bash
for tree in src source core; do
    bash payment-tests.sh "$lab/$tree" "$lab/cache" > "$lab/$tree.log" 2>&1
done
python3 compare.py "$lab/src.log" "$lab/source.log" "$lab/core.log"
```

Each run compiles in a new offline container with four CPUs and a 4 GiB
limit. PostgreSQL runs inside the container under an unprivileged UID.
The driver omits cached 0.24.22 artifacts for the editable modules.
Only use clean trusted trees. The driver accepts local edits and the log
comparison trusts Maven output. Neither is a grading boundary.

Compare the class and method multiset, including repeated invocations.
The digest covers sorted UTF-8 `class#method` lines with LF endings.
Keep raw logs private. A missing report, skipped tests or build failure
prevents a complete match. See the [feasibility findings](../../results/killbill.md).
