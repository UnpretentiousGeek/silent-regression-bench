package org.killbill.bench;

import java.lang.reflect.Proxy;
import java.util.List;
import java.util.Map;

import javax.sql.DataSource;

import org.killbill.billing.account.glue.DefaultAccountModule;
import org.killbill.billing.invoice.api.InvoiceInternalApi;
import org.killbill.billing.lifecycle.glue.BusModule;
import org.killbill.billing.payment.glue.PaymentModule;
import org.killbill.billing.platform.api.KillbillConfigSource;
import org.killbill.billing.platform.glue.NotificationQueueModule;
import org.killbill.billing.tag.TagInternalApi;
import org.killbill.billing.tenant.api.TenantInternalApi;
import org.killbill.billing.tenant.api.TenantUserApi;
import org.killbill.billing.util.api.TagUserApi;
import org.killbill.billing.util.glue.AuditModule;
import org.killbill.billing.util.glue.CacheModule;
import org.killbill.billing.util.glue.CallContextModule;
import org.killbill.billing.util.glue.ConfigModule;
import org.killbill.billing.util.glue.EventModule;
import org.killbill.billing.util.glue.IDBISetup;
import org.killbill.billing.util.glue.KillBillModule;
import org.killbill.billing.util.glue.NonEntityDaoModule;
import org.killbill.billing.util.optimizer.BusDispatcherOptimizer;
import org.killbill.billing.util.optimizer.BusDispatcherOptimizerNoop;
import org.killbill.billing.util.optimizer.BusOptimizer;
import org.killbill.billing.util.optimizer.BusOptimizerNoop;
import org.killbill.clock.Clock;
import org.killbill.clock.DefaultClock;
import org.killbill.commons.jdbi.guice.DBIProvider;
import org.killbill.commons.jdbi.notification.DatabaseTransactionNotificationApi;
import org.killbill.commons.jdbi.transaction.NotificationTransactionHandler;
import org.killbill.commons.jdbi.transaction.RestartTransactionRunner;
import org.killbill.commons.locker.GlobalLocker;
import org.killbill.commons.locker.memory.MemoryGlobalLocker;
import org.killbill.commons.metrics.api.MetricRegistry;
import org.killbill.commons.metrics.impl.NoOpMetricRegistry;
import org.killbill.queue.DefaultQueueLifecycle;
import org.killbill.queue.InTransaction;
import org.skife.jdbi.v2.DBI;
import org.skife.jdbi.v2.IDBI;
import org.skife.jdbi.v2.ResultSetMapperFactory;
import org.skife.jdbi.v2.tweak.ResultSetMapper;
import org.skife.jdbi.v2.tweak.TransactionHandler;

import com.google.inject.name.Names;

/** Runs the payment module with real accounts, queues and storage. Billing domains it does not need are inert. */
final class EngineModule extends KillBillModule {

    private final DataSource dataSource;

    EngineModule(final Map<String, String> config, final DataSource dataSource) {
        super(new KillbillConfigSource() {
            @Override
            public String getString(final String name) {
                return config.get(name);
            }
        });
        this.dataSource = dataSource;
    }

    @Override
    protected void configure() {
        bind(Clock.class).to(DefaultClock.class).asEagerSingleton();
        bind(MetricRegistry.class).to(NoOpMetricRegistry.class).asEagerSingleton();
        bind(GlobalLocker.class).toInstance(new MemoryGlobalLocker());
        bindDatabase();

        install(new BusModule(BusModule.BusType.PERSISTENT, false, configSource));
        install(new NotificationQueueModule(configSource));
        bind(BusOptimizer.class).to(BusOptimizerNoop.class).asEagerSingleton();
        bind(BusDispatcherOptimizer.class).to(BusDispatcherOptimizerNoop.class).asEagerSingleton();

        install(new CacheModule(configSource));
        install(new ConfigModule(configSource));
        install(new EventModule(configSource));
        install(new CallContextModule(configSource));
        install(new AuditModule(configSource));
        install(new NonEntityDaoModule(configSource));
        install(new DefaultAccountModule(configSource));
        install(new PaymentModule(configSource));

        inert(InvoiceInternalApi.class);
        inert(TenantInternalApi.class);
        inert(TenantUserApi.class);
        inert(TagInternalApi.class);
        inert(TagUserApi.class);
    }

    private void bindDatabase() {
        final DatabaseTransactionNotificationApi notifications = new DatabaseTransactionNotificationApi();
        final TransactionHandler handler = new RestartTransactionRunner(new NotificationTransactionHandler(notifications));
        final DBI dbi = (DBI) new DBIProvider(null, dataSource, handler).get();
        for (final ResultSetMapperFactory factory : IDBISetup.mapperFactoriesToRegister()) {
            dbi.registerMapper(factory);
        }
        for (final ResultSetMapper<?> mapper : IDBISetup.mappersToRegister()) {
            dbi.registerMapper(mapper);
        }
        InTransaction.setupDBI(dbi);
        bind(DatabaseTransactionNotificationApi.class).toInstance(notifications);
        bind(DataSource.class).toInstance(dataSource);
        bind(IDBI.class).toInstance(dbi);
        bind(IDBI.class).annotatedWith(Names.named(IDBISetup.MAIN_RO_IDBI_NAMED)).toInstance(dbi);
        bind(IDBI.class).annotatedWith(Names.named(DefaultQueueLifecycle.QUEUE_NAME)).toInstance(dbi);
    }

    private <T> void inert(final Class<T> api) {
        bind(api).toInstance(api.cast(Proxy.newProxyInstance(api.getClassLoader(), new Class<?>[]{api}, (proxy, method, args) -> {
            if (method.getDeclaringClass() == Object.class) {
                switch (method.getName()) {
                    case "hashCode":
                        return System.identityHashCode(proxy);
                    case "equals":
                        return proxy == args[0];
                    default:
                        return "inert " + api.getSimpleName();
                }
            }
            return List.class.isAssignableFrom(method.getReturnType()) ? List.of() : null;
        })));
    }
}
