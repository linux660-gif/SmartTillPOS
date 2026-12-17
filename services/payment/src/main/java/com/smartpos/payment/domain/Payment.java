package com.smartpos.payment.domain;

import jakarta.persistence.CascadeType;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.Id;
import jakarta.persistence.OneToMany;
import jakarta.persistence.OrderBy;
import jakarta.persistence.Table;
import jakarta.persistence.Version;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

/**
 * One payment attempt for a sale or a supplier invoice, made of one or more splits.
 * Status changes go through the methods below so the rules stay in one place.
 */
@Entity
@Table(name = "payments")
public class Payment {

    @Id
    private UUID id;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 8)
    private PaymentDirection direction;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 24)
    private PaymentStatus status;

    @Enumerated(EnumType.STRING)
    @Column(name = "reference_type", nullable = false, length = 32)
    private ReferenceType referenceType;

    @Column(name = "reference_id", nullable = false)
    private UUID referenceId;

    @Column(nullable = false, length = 3)
    private String currency;

    @Column(name = "total_amount", nullable = false, precision = 19, scale = 2)
    private BigDecimal totalAmount;

    @Column(name = "refunded_amount", nullable = false, precision = 19, scale = 2)
    private BigDecimal refundedAmount = BigDecimal.ZERO;

    @Column(name = "till_id", length = 64)
    private String tillId;

    @Column(name = "created_by", nullable = false, length = 64)
    private String createdBy;

    @Column(name = "idempotency_key", length = 128, unique = true)
    private String idempotencyKey;

    @Column(name = "request_hash", nullable = false, length = 64)
    private String requestHash;

    @Column(name = "correlation_id", length = 64)
    private String correlationId;

    @Column(name = "failure_reason", length = 500)
    private String failureReason;

    /** Optimistic lock so two callbacks or a cancel and a callback cannot both settle the same payment. */
    @Version
    private Long version;

    @Column(name = "created_at", nullable = false)
    private Instant createdAt;

    @Column(name = "updated_at", nullable = false)
    private Instant updatedAt;

    @Column(name = "completed_at")
    private Instant completedAt;

    @OneToMany(mappedBy = "payment", cascade = CascadeType.ALL, orphanRemoval = true)
    @OrderBy("sequenceNo ASC")
    private List<PaymentSplit> splits = new ArrayList<>();

    protected Payment() {
        // for JPA
    }

    public Payment(UUID id, PaymentDirection direction, ReferenceType referenceType, UUID referenceId,
                   String currency, BigDecimal totalAmount, String tillId, String createdBy,
                   String idempotencyKey, String requestHash, String correlationId, Instant now) {
        this.id = id;
        this.direction = direction;
        this.status = PaymentStatus.PENDING;
        this.referenceType = referenceType;
        this.referenceId = referenceId;
        this.currency = currency;
        this.totalAmount = totalAmount;
        this.tillId = tillId;
        this.createdBy = createdBy;
        this.idempotencyKey = idempotencyKey;
        this.requestHash = requestHash;
        this.correlationId = correlationId;
        this.createdAt = now;
        this.updatedAt = now;
    }

    public PaymentSplit addSplit(int sequenceNo, PaymentMethod method, BigDecimal amount, Instant now) {
        PaymentSplit split = new PaymentSplit(UUID.randomUUID(), this, sequenceNo, method, amount, now);
        splits.add(split);
        return split;
    }

    public void markCaptured(Instant now) {
        this.status = PaymentStatus.CAPTURED;
        this.completedAt = now;
        this.updatedAt = now;
    }

    /** Ends a payment that did not complete: FAILED (a split was declined) or CANCELLED (stopped by a person or timeout). */
    public void markEnded(PaymentStatus endStatus, String reason, Instant now) {
        if (endStatus != PaymentStatus.FAILED && endStatus != PaymentStatus.CANCELLED) {
            throw new IllegalArgumentException("Not an ending status: " + endStatus);
        }
        this.status = endStatus;
        this.failureReason = truncate(reason, 500);
        this.updatedAt = now;
    }

    public void applyRefund(BigDecimal amount, Instant now) {
        this.refundedAmount = this.refundedAmount.add(amount);
        this.status = this.refundedAmount.compareTo(this.totalAmount) >= 0
                ? PaymentStatus.REFUNDED
                : PaymentStatus.PARTIALLY_REFUNDED;
        this.updatedAt = now;
    }

    public void touch(Instant now) {
        this.updatedAt = now;
    }

    public BigDecimal refundable() {
        return totalAmount.subtract(refundedAmount);
    }

    public boolean isPending() {
        return status == PaymentStatus.PENDING;
    }

    private static String truncate(String value, int max) {
        if (value == null) {
            return null;
        }
        return value.length() <= max ? value : value.substring(0, max);
    }

    public UUID getId() {
        return id;
    }

    public PaymentDirection getDirection() {
        return direction;
    }

    public PaymentStatus getStatus() {
        return status;
    }

    public ReferenceType getReferenceType() {
        return referenceType;
    }

    public UUID getReferenceId() {
        return referenceId;
    }

    public String getCurrency() {
        return currency;
    }

    public BigDecimal getTotalAmount() {
        return totalAmount;
    }

    public BigDecimal getRefundedAmount() {
        return refundedAmount;
    }

    public String getTillId() {
        return tillId;
    }

    public String getCreatedBy() {
        return createdBy;
    }

    public String getIdempotencyKey() {
        return idempotencyKey;
    }

    public String getRequestHash() {
        return requestHash;
    }

    public String getCorrelationId() {
        return correlationId;
    }

    public String getFailureReason() {
        return failureReason;
    }

    public Long getVersion() {
        return version;
    }

    public Instant getCreatedAt() {
        return createdAt;
    }

    public Instant getUpdatedAt() {
        return updatedAt;
    }

    public Instant getCompletedAt() {
        return completedAt;
    }

    public List<PaymentSplit> getSplits() {
        return splits;
    }
}
