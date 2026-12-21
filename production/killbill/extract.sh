#!/usr/bin/env bash
# Export only the source reactor needed for the pinned payment tests.
set -euo pipefail
src=${1:?Kill Bill checkout}
out=${2:?new directory}
pin=4f3fa45dbb044ed5d65cccebb0beadbc5d1b2899
[[ $(git -C "$src" rev-parse HEAD) == "$pin" ]] || {
    echo "Expected Kill Bill $pin" >&2
    exit 1
}
modules=(api util payment)
case ${3:-source} in
    source) modules+=(tenant account catalog subscription entitlement junction usage invoice) ;;
    core) ;;
    *) echo "Use source or core" >&2; exit 2 ;;
esac
mkdir -- "$out"
git -C "$src" archive "$pin" LICENSE pom.xml spotbugs-exclude.xml \
    "${modules[@]}" |
    tar -xf - -C "$out"
cd "$out"
sed -i -E '
    /<project /i <!-- Silent Regression Bench narrowed the module list for payment development. -->
' pom.xml
for module in $(sed -n 's|.*<module>\(.*\)</module>.*|\1|p' pom.xml); do
    if [[ ! -d $module ]]; then
        sed -i "\|<module>$module</module>|d" pom.xml
    fi
done
echo "Derived from https://github.com/killbill/killbill/tree/$pin (${3:-source})" > ORIGIN.txt
find . -name '*.java' | wc -l
