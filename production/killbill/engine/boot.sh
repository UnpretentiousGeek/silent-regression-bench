#!/bin/bash
# Only the controller supplies this script. No build scripts are accepted.
set -eo pipefail
export CATALINA_BASE=/tmp/tomcat CATALINA_TMPDIR=/tmp TOMCAT_DISABLE_GC_LOGGING=1
export CATALINA_PID=/tmp/tomcat.pid TOMCAT_JAVA_XMS=128m TOMCAT_JAVA_XMX=768m
export KB_org_killbill_security_shiroResourcePath=/tmp/shiro.ini
envsubst < /var/lib/killbill/config/shiro.ini.template > /tmp/shiro.ini
cp -R /var/lib/tomcat "$CATALINA_BASE"
cd "$CATALINA_BASE"
sed -i '/-Xrunjdwp:/d; /-Dcom.sun.management.jmxremote/d; /-Djava.rmi.server.hostname/d' bin/setenv.sh
printf '127.0.0.1 localhost gateway db app %s\n' "$(hostname)" > /tmp/hosts
export JAVA_OPTS="-Djdk.net.hosts.file=/tmp/hosts -XX:ActiveProcessorCount=2"
# Retain trusted resources but never fall back to a deleted upstream class.
python3 - <<'PY'
from pathlib import Path
from zipfile import ZipFile
for name in ("payment", "internal-api", "util"):
    path = Path(f"webapps/ROOT/WEB-INF/lib/killbill-{name}-0.24.22.jar")
    with ZipFile(path) as old, ZipFile(path.with_suffix(".new"), "w") as new:
        for item in old.infolist():
            if not item.filename.endswith(".class"):
                new.writestr(item, old.read(item))
    path.with_suffix(".new").replace(path)
PY
tar -C webapps/ROOT/WEB-INF -xf -
exec /usr/share/tomcat/bin/catalina.sh run
