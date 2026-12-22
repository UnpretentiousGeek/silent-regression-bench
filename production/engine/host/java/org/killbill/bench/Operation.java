package org.killbill.bench;

/** One client request to move money. The row exists before the engine or the gateway sees it. */
final class Operation {

    static final String CHARGE = "charge";
    static final String REFUND = "refund";

    final String id;
    final String kind;
    final String idempotencyKey;
    final String orderId;
    final String chargeId;
    final long amount;
    final String currency;
    final String paymentMethod;
    /** What the gateway reported: null until known, then succeeded or failed. */
    final String gatewayStatus;
    final String gatewayId;
    final String failureCode;

    Operation(final String id, final String kind, final String idempotencyKey, final String orderId, final String chargeId,
              final long amount, final String currency, final String paymentMethod,
              final String gatewayStatus, final String gatewayId, final String failureCode) {
        this.id = id;
        this.kind = kind;
        this.idempotencyKey = idempotencyKey;
        this.orderId = orderId;
        this.chargeId = chargeId;
        this.amount = amount;
        this.currency = currency;
        this.paymentMethod = paymentMethod;
        this.gatewayStatus = gatewayStatus;
        this.gatewayId = gatewayId;
        this.failureCode = failureCode;
    }

    boolean isCharge() {
        return CHARGE.equals(kind);
    }
}
