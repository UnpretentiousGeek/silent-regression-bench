# Hosted payment core

Use the [core export and Maven cache](EXTRACTION.md) on Linux amd64.
The trusted build needs the Maven packaging plugins. The runtime needs
the three Docker images pinned by digest in [hosted.sh](hosted.sh).
Run from this directory with a new output directory for the JARs.

```bash
set -euo pipefail
bash build-core.sh "$lab/core" "$lab/cache" "$lab/jars"
for repeat in 1 2; do
    for scenario in normal loss; do
        bash hosted.sh "$lab/core" "$lab/jars" "$scenario"
    done
done
```

The [offline build](build-core.sh) discards cached copies of the editable
modules. The runner installs the three rebuilt JARs in the release web
application, checks their hashes at each boot and checks JVM class origins.
The release supplies the remaining billing services, Tomcat and HTTP API.
The [adapter](adapter.py) compiles a local simulator binding from the
exported external payment plugin. That one class takes precedence over
the JAR. No live provider is configured.

Each invocation creates a private Docker network with no published ports,
a MariaDB server, the application and a [simulated provider](hosted-gateway.py).
The provider records each debit in SQLite before replying. It does not
deduplicate. The [client](hosted-client.py) submits four USD 12 purchases,
repeats the first and overlaps the middle two requests. The loss scenario
drops the fourth provider response and withholds its lookup result until
the application has stopped. Both scenarios kill the application after
the fourth HTTP response, keep both databases running, restart the application
and resubmit the fourth key. The [checker](check.py) compares intent, HTTP
results and all provider debits by identity and amount. A client overlap
does not prove simultaneous execution inside the payment processor.

The client reads the fourth transaction just before shutdown and records
its public payment and transaction IDs outside the application. Expect
`SUCCESS` in the normal scenario and `PENDING` after response loss. The
restored application must report `SUCCESS` for the original IDs. The
loss case requires an available lookup after the first process has exited.
Once the original evidence passes, the client replays two altered copies
against the checker. One adds a debit. The other changes USD 12 to USD 13.
Neither replay changes application code or provider records.

Use trusted development code only. The gateway and client share a container.
The database and gateway are reachable from the host application on the
internal network. This setup has no submission isolation or calibrated
settlement deadline. Preserve failed triggers separately from payment
failures. Keep logs private. Cleanup discards containers and their data.
