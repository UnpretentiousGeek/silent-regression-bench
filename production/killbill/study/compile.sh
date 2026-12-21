#!/bin/bash
set -euo pipefail
lib=/var/lib/tomcat/webapps/ROOT/WEB-INF/lib
deps=$(find "$lib" -name '*.jar' | grep -Ev '/killbill-(internal-api|util|payment)-0.24.22.jar$' | paste -sd:)
echo "classes:api/src/main/resources:payment/src/main/resources:util/src/main/resources:$deps" > classpath
if [[ ${1:-} == classpath ]]; then exit 0; fi
find api/src/main util/src/main payment/src/main -name '*.java' > sources
mkdir -p classes
javac --release 11 -proc:none -cp "$deps" -d classes @sources
