#!/usr/bin/env bash
# Trusted reference builds only. No submitted code or live endpoints.
set -Eeuo pipefail
jars=$(realpath "${1:?built jars}")
level=${2:?round 0-5}
[[ $level =~ ^[0-5]$ ]]
cd "$(dirname "$0")"
(cd "$jars" && sha256sum -c SHA256SUMS)
kb=killbill/killbill@sha256:e135615bd14f8ff52d258a4b6a936b4cd0276e30a874a7e2c4690f7a1e28f7f1
db=killbill/mariadb@sha256:ae4b7531c932b24e19bf48481865cae8af02a6cfce285bf3d10bffe8ea887d08
py=python@sha256:83a3d520b9b3bb2e3e81f8fec33f263e4f51c64f08673e16aba0830a2d4a5a4b
net=engine-$(cat /proc/sys/kernel/random/uuid)
docker network create --internal "$net" >/dev/null
cleanup() {
    docker rm -fv "$net-app" "$net-db" "$net-gw" >/dev/null 2>&1 || true
    docker network rm "$net" >/dev/null
}
trap cleanup EXIT
docker run -d --pull never --network "$net" --network-alias db --name "$net-db" \
    --tmpfs /var/lib/mysql:rw,size=768m \
    -e MYSQL_ROOT_PASSWORD=localonly "$db" >/dev/null
docker run -d --pull never --network "$net" --network-alias gateway --name "$net-gw" \
    "$py" python -c "$(cat gateway.py)" >/dev/null
docker create --pull never --network "$net" --network-alias app --name "$net-app" \
    -e KB_ADMIN_PASSWORD=localonly -e SRB_ENGINE=1 -e SRB_PASSWORD=synthetic \
    -e SRB_DB=jdbc:mysql://db:3306/merchant \
    -e KILLBILL_DAO_URL=jdbc:mysql://db:3306/killbill -e KILLBILL_DAO_USER=root \
    -e KILLBILL_DAO_PASSWORD=localonly -e KB_org_killbill_payment_janitor_pending_retries=10s,10s,10s,10s,10s \
    "$kb" bash -ec '(cd webapps/ROOT/WEB-INF/lib && sha256sum -c /tmp/SHA256SUMS)
    exec /var/lib/killbill/killbill.sh' >/dev/null
for name in internal-api util payment; do
    docker cp "$jars/killbill-$name-0.24.22.jar" "$net-app:/var/lib/tomcat/webapps/ROOT/WEB-INF/lib/"
done
docker cp "$jars/SHA256SUMS" "$net-app:/tmp/"
sql() { docker exec -i "$net-db" mariadb --protocol=tcp -uroot -plocalonly "$@"; }
for i in {1..100}; do
    if sql -e 'SELECT 1 FROM killbill.accounts LIMIT 1' </dev/null &>/dev/null; then break; fi
    sleep 1
done
sql -e "CREATE DATABASE merchant; CREATE USER 'merchant'@'%' IDENTIFIED BY 'synthetic';
GRANT SELECT, UPDATE, INSERT ON merchant.* TO 'merchant'@'%';" </dev/null
sql merchant < schema.sql
client() {
    docker exec -i -w /tmp "$net-gw" python - "$level" "$1" < client.py
}
trap 'docker logs "$net-app" 2>&1 | grep -Ei "merchant dispatch|merchant lookup|Caused by:|Exception:|ERROR|WARN" | tail -8 | cut -c1-500 || true; docker logs --tail 4 "$net-gw" 2>&1' ERR
docker start "$net-app" >/dev/null
client before
docker kill "$net-app" >/dev/null
docker exec "$net-gw" touch /tmp/released
docker start "$net-app" >/dev/null
client after
echo "round=$level elapsed_seconds=$SECONDS"
