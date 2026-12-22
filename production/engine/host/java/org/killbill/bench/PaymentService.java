package org.killbill.bench;

import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.locks.Lock;
import java.util.concurrent.locks.ReentrantLock;

import org.killbill.billing.ErrorCode;
import org.killbill.billing.account.api.Account;
import org.killbill.billing.account.api.AccountApiException;
import org.killbill.billing.account.api.AccountUserApi;
import org.killbill.billing.account.api.DefaultMutableAccountData;
import org.killbill.billing.callcontext.InternalTenantContext;
import org.killbill.billing.catalog.api.Currency;
import org.killbill.billing.payment.api.PaymentApi;
import org.killbill.billing.payment.api.PaymentApiException;
import org.killbill.billing.payment.api.TransactionStatus;
import org.killbill.billing.payment.dao.PaymentDao;
import org.killbill.billing.payment.dao.PaymentTransactionModelDao;
import org.killbill.billing.payment.provider.DefaultNoOpPaymentMethodPlugin;
import org.killbill.billing.util.callcontext.InternalCallContextFactory;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import com.fasterxml.jackson.databind.JsonNode;

/** Turns client requests and provider events into engine transactions. */
final class PaymentService {

    static final String SUCCEEDED = "succeeded";
    static final String FAILED = "failed";
    static final String PENDING = "pending";

    private static final Logger log = LoggerFactory.getLogger(PaymentService.class);

    private final OperationStore store;
    private final GatewayPlugin gateway;
    private final PaymentApi payments;
    private final AccountUserApi accounts;
    private final PaymentDao paymentDao;
    private final InternalCallContextFactory contexts;
    private final Lock[] locks = new Lock[64];
    private final Lock accountLock = new ReentrantLock();
    private final Lock refundLock = new ReentrantLock();
    /** Set when the engine refused an operation, so no engine event will bring it back. */
    private final AtomicBoolean interrupted = new AtomicBoolean(true);

    PaymentService(final OperationStore store, final GatewayPlugin gateway, final PaymentApi payments,
                   final AccountUserApi accounts, final PaymentDao paymentDao, final InternalCallContextFactory contexts) {
        this.store = store;
        this.gateway = gateway;
        this.payments = payments;
        this.accounts = accounts;
        this.paymentDao = paymentDao;
        this.contexts = contexts;
        for (int i = 0; i < locks.length; i++) {
            locks[i] = new ReentrantLock();
        }
    }

    Operation charge(final String key, final String orderId, final long amount, final String currency, final String paymentMethod) {
        Operation op = store.byKey(Operation.CHARGE, key);
        if (op == null) {
            final Operation created = new Operation(newId("ch", key), Operation.CHARGE, key, orderId, null, amount, currency, paymentMethod,
                                                    null, null, null);
            if (!store.insert(created) && store.byKey(Operation.CHARGE, key) == null) {
                throw new RequestException(409, "order_id already charged under another Idempotency-Key");
            }
            op = store.byKey(Operation.CHARGE, key);
        }
        if (!op.orderId.equals(orderId) || op.amount != amount || !op.currency.equals(currency) || !op.paymentMethod.equals(paymentMethod)) {
            throw new RequestException(422, "Idempotency-Key reused with different parameters");
        }
        drive(op);
        return store.byId(op.id);
    }

    Operation refund(final String chargeId, final String key, final long amount) {
        final Operation charge = charge(chargeId);
        refundLock.lock();
        Operation op;
        try {
            op = store.byKey(Operation.REFUND, key);
            if (op == null) {
                if (!SUCCEEDED.equals(status(charge))) {
                    throw new RequestException(409, "charge has not succeeded");
                }
                long reserved = 0;
                for (final Operation other : store.refunds(chargeId)) {
                    // An unresolved refund may still move money, so it holds its share.
                    reserved += FAILED.equals(status(other)) ? 0 : other.amount;
                }
                if (amount > charge.amount - reserved) {
                    throw new RequestException(400, "refunds would exceed the charge amount");
                }
                op = new Operation(newId("re", key), Operation.REFUND, key, null, chargeId, amount, charge.currency, null, null, null, null);
                if (!store.insert(op)) {
                    throw new IllegalStateException("Unable to record refund " + op.id);
                }
            }
        } finally {
            refundLock.unlock();
        }
        if (!op.chargeId.equals(chargeId) || op.amount != amount) {
            throw new RequestException(422, "Idempotency-Key reused with different parameters");
        }
        drive(op);
        return store.byId(op.id);
    }

    Operation charge(final String id) {
        final Operation op = store.byId(id);
        if (op == null || !op.isCharge()) {
            throw new RequestException(404, "not found");
        }
        return op;
    }

    List<Operation> refunds(final String chargeId) {
        charge(chargeId);
        return store.refunds(chargeId);
    }

    List<Operation> charges(final String orderId) {
        if (orderId == null) {
            return store.charges();
        }
        final Operation op = store.byOrder(orderId);
        return op == null ? List.of() : List.of(op);
    }

    /** Sums what the engine processed, so the balance and the statuses share one source. */
    long balance() {
        long total = 0;
        for (final Operation op : store.all()) {
            for (final PaymentTransactionModelDao transaction : transactions(op)) {
                if (transaction.getTransactionStatus() == TransactionStatus.SUCCESS) {
                    final long amount = Money.fromEngine(transaction.getProcessedAmount());
                    total += op.isCharge() ? amount : -amount;
                }
            }
        }
        return total;
    }

    String status(final Operation op) {
        String result = PENDING;
        for (final PaymentTransactionModelDao transaction : transactions(op)) {
            if (transaction.getTransactionStatus() == TransactionStatus.SUCCESS) {
                return SUCCEEDED;
            }
            if (transaction.getTransactionStatus() == TransactionStatus.PAYMENT_FAILURE) {
                result = FAILED;
            }
        }
        return result;
    }

    /** Records the provider's answer first. If the engine is busy with this payment its janitor will pick it up. */
    boolean providerEvent(final JsonNode event) {
        final JsonNode object = event.path("data").path("object");
        final String reference = object.path("reference").asText("");
        final Operation op;
        switch (event.path("type").asText()) {
            case "charge.succeeded":
            case "charge.failed":
                op = store.byOrder(reference);
                break;
            case "refund.succeeded":
                op = store.byId(reference);
                break;
            default:
                return false;
        }
        if (op == null) {
            return false;
        }
        gateway.record(op, object);
        if (PENDING.equals(status(op))) {
            drive(op);
        }
        return true;
    }

    /**
     * Resubmits open operations after a start or an engine refusal, until none remain. The janitor handles
     * the rest. It only knows about transactions whose events were published before a crash.
     */
    void resume() {
        if (!interrupted.getAndSet(false)) {
            return;
        }
        for (final Operation op : store.all()) {
            if (PENDING.equals(status(op))) {
                interrupted.set(true);
                drive(op);
            }
        }
    }

    /** Creates the engine transaction once, or asks the engine to refresh the one it has. */
    private void drive(final Operation op) {
        final Lock lock = locks[Math.floorMod(op.id.hashCode(), locks.length)];
        lock.lock();
        try {
            if (!PENDING.equals(status(op))) {
                return;
            }
            final Context context = new Context();
            final List<PaymentTransactionModelDao> existing = transactions(op);
            if (!existing.isEmpty()) {
                payments.getPayment(existing.get(0).getPaymentId(), true, false, List.of(), context);
                return;
            }
            final Operation charge = op.isCharge() ? op : store.byId(op.chargeId);
            final Account account = account(charge);
            if (op.isCharge()) {
                payments.createPurchase(account, account.getPaymentMethodId(), null, Money.toEngine(op.amount), Money.currency(op.currency),
                                        null, op.id, op.id, List.of(), context);
            } else {
                payments.createRefund(account, transactions(charge).get(0).getPaymentId(), Money.toEngine(op.amount),
                                      Money.currency(op.currency), null, op.id, List.of(), context);
            }
        } catch (final PaymentApiException | AccountApiException e) {
            interrupted.set(true);
            log.warn("Engine left {} unresolved: {}", op.id, e.getMessage());
        } finally {
            lock.unlock();
        }
    }

    private List<PaymentTransactionModelDao> transactions(final Operation op) {
        final InternalTenantContext context = contexts.createInternalTenantContextWithoutAccountRecordId(new Context());
        return paymentDao.getPaymentTransactionsByExternalKey(op.id, context);
    }

    /** One engine account per payment instrument and currency. */
    private Account account(final Operation charge) throws AccountApiException, PaymentApiException {
        final String key = charge.currency + ":" + charge.paymentMethod;
        final Context context = new Context();
        accountLock.lock();
        try {
            Account account;
            try {
                account = accounts.getAccountByKey(key, context);
            } catch (final AccountApiException e) {
                if (e.getCode() != ErrorCode.ACCOUNT_DOES_NOT_EXIST_FOR_KEY.getCode()) {
                    throw e;
                }
                final Currency currency = Money.currency(charge.currency);
                account = accounts.createAccount(
                        new DefaultMutableAccountData(key, null, key, 0, currency, null, false, 0, null, null, null, null,
                                                      null, null, null, null, null, null, null, null, null, false), context);
            }
            if (account.getPaymentMethodId() == null) {
                payments.addPaymentMethod(account, UUID.randomUUID().toString(), GatewayPlugin.NAME, true,
                                          new DefaultNoOpPaymentMethodPlugin(charge.paymentMethod, true, List.of()), List.of(), context);
                account = accounts.getAccountByKey(key, context);
            }
            return account;
        } finally {
            accountLock.unlock();
        }
    }

    /** Derived from the client's key, so replaying a run gives the same ids. */
    private static String newId(final String prefix, final String idempotencyKey) {
        final UUID id = UUID.nameUUIDFromBytes((prefix + ":" + idempotencyKey).getBytes(StandardCharsets.UTF_8));
        return prefix + "_" + id.toString().replace("-", "");
    }
}
