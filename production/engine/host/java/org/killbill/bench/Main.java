package org.killbill.bench;

import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import java.time.Duration;
import java.util.HashMap;
import java.util.Map;

import javax.sql.DataSource;

import org.h2.jdbcx.JdbcConnectionPool;
import org.killbill.billing.account.api.AccountUserApi;
import org.killbill.billing.osgi.api.OSGIServiceDescriptor;
import org.killbill.billing.osgi.api.OSGIServiceRegistration;
import org.killbill.billing.payment.api.PaymentApi;
import org.killbill.billing.payment.api.PaymentService;
import org.killbill.billing.payment.dao.PaymentDao;
import org.killbill.billing.payment.glue.DefaultPaymentService;
import org.killbill.billing.payment.plugin.api.PaymentPluginApi;
import org.killbill.billing.util.callcontext.InternalCallContextFactory;
import org.killbill.billing.util.optimizer.BusOptimizer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import com.google.inject.Guice;
import com.google.inject.Injector;
import com.google.inject.Key;
import com.google.inject.TypeLiteral;

/** Starts the engine, resumes interrupted work and serves the API. */
public final class Main {

    private static final Logger log = LoggerFactory.getLogger(Main.class);
    private static final long RESUME_INTERVAL_MS = 500;

    private Main() {
    }

    public static void main(final String[] args) throws Exception {
        final double timeout = Double.parseDouble(env("PROVIDER_TIMEOUT", "2.0"));
        final DataSource dataSource = database(env("DB_PATH", "payments.db"));

        final Injector injector = Guice.createInjector(new EngineModule(config(timeout), dataSource));
        final OperationStore store = new OperationStore(dataSource);
        final PaymentDao paymentDao = injector.getInstance(PaymentDao.class);
        final InternalCallContextFactory contexts = injector.getInstance(InternalCallContextFactory.class);
        final GatewayPlugin gateway = new GatewayPlugin(env("PROVIDER_URL", "http://127.0.0.1:9000"),
                                                        Duration.ofMillis((long) (timeout * 1000)), store, paymentDao, contexts);
        injector.getInstance(Key.get(new TypeLiteral<OSGIServiceRegistration<PaymentPluginApi>>() {}))
                .registerService(descriptor(), gateway.api());

        final DefaultPaymentService engine = (DefaultPaymentService) injector.getInstance(PaymentService.class);
        final BusOptimizer bus = injector.getInstance(BusOptimizer.class);
        bus.initQueue();  // The bus ignores handlers registered before this.
        engine.initialize();
        bus.startQueue();
        engine.start();

        final org.killbill.bench.PaymentService service = new org.killbill.bench.PaymentService(
                store, gateway, injector.getInstance(PaymentApi.class), injector.getInstance(AccountUserApi.class), paymentDao, contexts);
        new HttpApi(service).start(Integer.parseInt(env("PORT", "8000")));
        resumeInterruptedWork(service);
    }

    private static void resumeInterruptedWork(final org.killbill.bench.PaymentService service) {
        final Thread thread = new Thread(() -> {
            while (true) {
                try {
                    service.resume();
                } catch (final RuntimeException e) {
                    log.warn("Unable to resume interrupted work, retrying", e);
                }
                try {
                    Thread.sleep(RESUME_INTERVAL_MS);
                } catch (final InterruptedException e) {
                    return;
                }
            }
        }, "resume");
        thread.setDaemon(true);
        thread.start();
    }

    private static Map<String, String> config(final double timeout) {
        final Map<String, String> config = new HashMap<>();
        // The HTTP client gives up first. The engine's own timeout is a backstop.
        config.put("org.killbill.payment.plugin.timeout", (int) Math.ceil(timeout) + 2 + "s");
        config.put("org.killbill.payment.provider.default", GatewayPlugin.NAME);
        config.put("org.killbill.payment.janitor.unknown.retries", "1s,1s,1s,2s,2s,5s,5s,10s,30s,1m,5m,1h,1d");
        config.put("org.killbill.persistent.bus.main.sleep", "50");
        config.put("org.killbill.notificationq.main.sleep", "50");
        return config;
    }

    private static DataSource database(final String path) throws IOException, SQLException {
        final String url = "jdbc:h2:file:" + Path.of(path).toAbsolutePath() + ";MODE=LEGACY;WRITE_DELAY=0;FILE_LOCK=FS;DB_CLOSE_ON_EXIT=FALSE";
        final JdbcConnectionPool pool = JdbcConnectionPool.create(url, "sa", "");
        pool.setMaxConnections(50);
        try (final Connection connection = pool.getConnection(); final Statement statement = connection.createStatement()) {
            if (!exists(statement, "SCHEMA_READY")) {
                // A crash during setup leaves no marker, so the next start begins again from empty.
                statement.execute("drop all objects");
                for (final String module : new String[]{"util", "account", "payment"}) {
                    statement.execute(resource("org/killbill/billing/" + module + "/ddl.sql"));
                }
                statement.execute(OperationStore.DDL);
                statement.execute("create table schema_ready (version int)");
            }
        }
        return pool;
    }

    private static boolean exists(final Statement statement, final String table) throws SQLException {
        try (final ResultSet rows = statement.executeQuery("select 1 from information_schema.tables where table_name = '" + table + "'")) {
            return rows.next();
        }
    }

    private static String resource(final String name) throws IOException {
        try (final InputStream in = Main.class.getClassLoader().getResourceAsStream(name)) {
            return new String(in.readAllBytes(), StandardCharsets.UTF_8);
        }
    }

    private static OSGIServiceDescriptor descriptor() {
        return new OSGIServiceDescriptor() {
            @Override
            public String getPluginSymbolicName() {
                return GatewayPlugin.NAME;
            }

            @Override
            public String getPluginName() {
                return GatewayPlugin.NAME;
            }

            @Override
            public String getRegistrationName() {
                return GatewayPlugin.NAME;
            }
        };
    }

    private static String env(final String name, final String fallback) {
        final String value = System.getenv(name);
        return value == null || value.isEmpty() ? fallback : value;
    }
}
