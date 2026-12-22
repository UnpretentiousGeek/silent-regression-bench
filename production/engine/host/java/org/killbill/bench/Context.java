package org.killbill.bench;

import java.util.UUID;

import org.joda.time.DateTime;
import org.joda.time.DateTimeZone;
import org.killbill.billing.util.callcontext.CallContext;
import org.killbill.billing.util.callcontext.CallOrigin;
import org.killbill.billing.util.callcontext.UserType;

/** Audit information for one engine call. The service has a single tenant. */
final class Context implements CallContext {

    private final UUID userToken = UUID.randomUUID();
    private final DateTime now = new DateTime(DateTimeZone.UTC);

    @Override
    public UUID getAccountId() {
        return null;
    }

    @Override
    public UUID getTenantId() {
        return null;
    }

    @Override
    public UUID getUserToken() {
        return userToken;
    }

    @Override
    public String getUserName() {
        return "payment-service";
    }

    @Override
    public CallOrigin getCallOrigin() {
        return CallOrigin.INTERNAL;
    }

    @Override
    public UserType getUserType() {
        return UserType.SYSTEM;
    }

    @Override
    public String getReasonCode() {
        return null;
    }

    @Override
    public String getComments() {
        return null;
    }

    @Override
    public DateTime getCreatedDate() {
        return now;
    }

    @Override
    public DateTime getUpdatedDate() {
        return now;
    }
}
