package com.smartpos.payment.security;

import java.util.Locale;


public record Actor(String userId, String role, String tillId) {

    public Actor {
        role = role == null ? "" : role.toUpperCase(Locale.ROOT);
    }

    public boolean isManager() {
        return "MANAGER".equals(role) || "ADMIN".equals(role);
    }
}
