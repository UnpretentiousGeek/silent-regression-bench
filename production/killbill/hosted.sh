#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
tree=$(realpath "${1:?core tree}")
jars=$(realpath "${2:?built jars}")
scenario=${3:?normal or loss}
export_settlement=0
if [[ $# == 4 ]]; then
    [[ ! -e $4 ]]
    export_settlement=1
fi
[[ $scenario == normal || $scenario == loss ]]
(cd "$jars" && sha256sum -c SHA256SUMS)
kb=killbill/killbill@sha256:e135615bd14f8ff52d258a4b6a936b4cd0276e30a874a7e2c4690f7a1e28f7f1
db=killbill/mariadb@sha256:ae4b7531c932b24e19bf48481865cae8af02a6cfce285bf3d10bffe8ea887d08
py=python@sha256:83a3d520b9b3bb2e3e81f8fec33f263e4f51c64f08673e16aba0830a2d4a5a4b
net=srb-$(cat /proc/sys/kernel/random/uuid)
docker network create --internal "$net" >/dev/null
cleanup() {
    docker rm -fv "$net-app" "$net-db" "$net-gw" >/dev/null 2>&1 || true
    docker network rm "$net" >/dev/null
}
trap cleanup EXIT
docker run -d --network "$net" --network-alias db --name "$net-db" \
    -e MYSQL_ROOT_PASSWORD=localonly "$db" >/dev/null
docker run -d --network "$net" --network-alias gateway --name "$net-gw" \
    -e SCENARIO="$scenario" -e EXPORT_SETTLEMENT="$export_settlement" "$py" python -c "$(cat hosted-gateway.py)" >/dev/null
docker create --network "$net" --network-alias app --name "$net-app" \
    -e KB_ADMIN_PASSWORD=localonly -e JAVA_TOOL_OPTIONS=-Xlog:class+load=info:file=/tmp/classes.log \
    -e KILLBILL_DAO_URL=jdbc:mysql://db:3306/killbill -e KILLBILL_DAO_USER=root \
    -e KILLBILL_DAO_PASSWORD=localonly -e KB_org_killbill_payment_janitor_pending_retries=15s,15s \
    "$kb" bash -ec 'if [ ! -e /tmp/built ]; then cp /tmp/original.java /tmp/ExternalPaymentProviderPlugin.java; python3 /tmp/adapter.py; touch /tmp/built; fi
    (cd webapps/ROOT/WEB-INF/lib && sha256sum -c /tmp/SHA256SUMS)
    exec /var/lib/killbill/killbill.sh' >/dev/null
plugin=payment/src/main/java/org/killbill/billing/payment/provider/ExternalPaymentProviderPlugin.java
lib=/var/lib/tomcat/webapps/ROOT/WEB-INF/lib
for name in internal-api util payment; do
    docker cp "$jars/killbill-$name-0.24.22.jar" "$net-app:$lib/"
done
docker cp "$jars/SHA256SUMS" "$net-app:/tmp/"
docker cp "$tree/$plugin" "$net-app:/tmp/original.java"
docker cp adapter.py "$net-app:/tmp/"
for i in {1..60}; do
    if docker exec "$net-db" mariadb --protocol=tcp -uroot -plocalonly -e 'SELECT 1 FROM killbill.accounts LIMIT 1' &>/dev/null; then
        echo "database ready seconds=$SECONDS"
        break
    fi
    sleep 1
done
docker exec "$net-db" mariadb --protocol=tcp -uroot -plocalonly -e 'SELECT 1 FROM killbill.accounts LIMIT 1' >/dev/null
docker cp check.py "$net-gw:/tmp/"
client() {
    docker exec -i -w /tmp "$net-gw" python - "$@" < hosted-client.py
}
trap 'docker logs --tail 15 "$net-app" 2>&1; docker logs --tail 5 "$net-db" 2>&1' ERR
docker start "$net-app" >/dev/null
client before
docker kill "$net-app" >/dev/null
docker exec "$net-gw" python -c '
import sqlite3
db = sqlite3.connect("/tmp/ledger")
rows = db.execute("select available from lookup join debit using(payment) where lost=1").fetchall()
assert not any(value for value, in rows)
print("Withheld lookups before exit", len(rows))
open("/tmp/release", "x").close()
'

docker start "$net-app" >/dev/null
client after
docker exec "$net-app" bash -ec '
    for name in internal-api util payment; do
        grep -m1 "source: .*WEB-INF/lib/killbill-$name-0.24.22.jar" /tmp/classes.log
    done
    grep -m1 "ExternalPaymentProviderPlugin source: .*WEB-INF/classes" /tmp/classes.log
'

echo "elapsed_seconds=$SECONDS"
if [[ $export_settlement == 1 ]]; then
    (set -C; docker exec "$net-gw" cat /tmp/settlement.json > "$4")
fi
