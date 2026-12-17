package com.smartpos.payment.security;

import java.util.Locale;

/**
 * The authenticated caller, built from the headers the API gateway injects after it validates the JWT.
 * Roles follow the README matrix: CASHIER, STOCK_CLERK, MANAGER, ADMIN.
 */
public record Actor(String userId, String role, String tillId) {

    public Actor {
        role = role == null ? "" : role.toUpperCase(Locale.ROOT);
    }

    /** Refunds, supplier payouts and reconciliation are manager or admin only. */
    public boolean isManager() {
        return "MANAGER".equals(role) || "ADMIN".equals(role);
    }
}
