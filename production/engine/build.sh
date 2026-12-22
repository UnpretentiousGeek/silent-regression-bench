#!/bin/sh
# Compile the engine into $1 (default: target). Libraries come from $2 (default: lib).
set -eu
cd "$(dirname "$0")"
out=${1:-target}
lib=${2:-lib}
if [ ! -d "$lib" ]; then
    mvn -q -B -f pom.xml -Dcheck.skip-all=true dependency:copy-dependencies \
        -DincludeScope=runtime -DoutputDirectory="$(pwd)/$lib" -Dmdep.useBaseVersion=true
fi
rm -rf "$out/classes"
mkdir -p "$out/classes"
find payment/java host/java -name '*.java' > "$out/sources.txt"
javac -nowarn -proc:none -encoding UTF-8 --release 17 -cp "$lib/*" -d "$out/classes" @"$out/sources.txt"
cp -r payment/resources/. "$out/classes/"
