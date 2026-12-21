#!/bin/bash
set -euo pipefail
exec java -Xmx384m -cp "$(cat classpath)" org.killbill.billing.payment.settlement.Settlement "$1"
