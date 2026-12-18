package com.smartpos.payment.domain;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.FetchType;
import jakarta.persistence.Id;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.ManyToOne;
import jakarta.persistence.Table;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.UUID;

/** One tender line of a payment, e.g. "KES 500 cash" or "KES 1,000 M-Pesa". */
@Entity
@Table(name = "payment_splits")
public class PaymentSplit {

    @Id
    private UUID id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "payment_id", nullable = false)
    private Payment payment;

    @Column(name = "sequence_no", nullable = false)
    private int sequenceNo;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 16)
    private PaymentMethod method;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 16)
    private SplitStatus status;

    @Column(nullable = false, precision = 19, scale = 2)
    private BigDecimal amount;

    @Column(name = "tendered_amount", precision = 19, scale = 2)
    private BigDecimal tenderedAmount;

    @Column(name = "change_amount", precision = 19, scale = 2)
    private BigDecimal changeAmount;

    @Column(name = "refunded_amount", nullable = false, precision = 19, scale = 2)
    private BigDecimal refundedAmount = BigDecimal.ZERO;

    @Column(name = "customer_phone", length = 16)
    private String customerPhone;

    @Column(name = "provider_reference", length = 128)
    private String providerReference;

    @Column(name = "provider_capture_reference", length = 128)
    private String providerCaptureReference;

    @Column(name = "provider_receipt", length = 64)
    private String providerReceipt;

    @Column(name = "redirect_url", length = 1000)
    private String redirectUrl;

    @Column(name = "failure_reason", length = 500)
    private String failureReason;

    @Column(name = "created_at", nullable = false)
    private Instant createdAt;

    @Column(name = "updated_at", nullable = false)
    private Instant updatedAt;

    @Column(name = "captured_at")
    private Instant capturedAt;

    protected PaymentSplit() {
        // for JPA
    }

    PaymentSplit(UUID id, Payment payment, int sequenceNo, PaymentMethod method, BigDecimal amount, Instant now) {
        this.id = id;
        this.payment = payment;
        this.sequenceNo = sequenceNo;
        this.method = method;
        this.amount = amount;
        this.status = SplitStatus.PENDING;
        this.createdAt = now;
        this.updatedAt = now;
    }

    public void setCashTender(BigDecimal tendered, BigDecimal change) {
        this.tenderedAmount = tendered;
        this.changeAmount = change;
    }

    public void setCustomerPhone(String phone) {
        this.customerPhone = phone;
    }

    public void markPending(String providerReference, String redirectUrl, Instant now) {
        this.status = SplitStatus.PENDING;
        this.providerReference = providerReference;
        this.redirectUrl = redirectUrl;
        this.updatedAt = now;
    }

    public void markCaptured(Instant now) {
        this.status = SplitStatus.CAPTURED;
        this.capturedAt = now;
        this.updatedAt = now;
    }

    public void markFailed(String reason, Instant now) {
        this.status = SplitStatus.FAILED;
        this.failureReason = truncate(reason, 500);
        this.updatedAt = now;
    }

    public void markCancelled(String reason, Instant now) {
        this.status = SplitStatus.CANCELLED;
        this.failureReason = truncate(reason, 500);
        this.updatedAt = now;
    }

    public void markReversed(Instant now) {
        this.status = SplitStatus.REVERSED;
        this.updatedAt = now;
    }

    public void markNeedsReview(String note, Instant now) {
        this.status = SplitStatus.NEEDS_REVIEW;
        this.failureReason = truncate(note, 500);
        this.updatedAt = now;
    }

    public void recordProviderIds(String providerReference, String captureReference, String receipt) {
        if (providerReference != null) {
            this.providerReference = providerReference;
        }
        if (captureReference != null) {
            this.providerCaptureReference = captureReference;
        }
        if (receipt != null) {
            this.providerReceipt = receipt;
        }
    }

    public void applyRefund(BigDecimal amount, Instant now) {
        this.refundedAmount = this.refundedAmount.add(amount);
        this.updatedAt = now;
    }

    public BigDecimal refundable() {
        return amount.subtract(refundedAmount);
    }

    public boolean isCaptured() {
        return status == SplitStatus.CAPTURED;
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

    public Payment getPayment() {
        return payment;
    }

    public int getSequenceNo() {
        return sequenceNo;
    }

    public PaymentMethod getMethod() {
        return method;
    }

    public SplitStatus getStatus() {
        return status;
    }

    public BigDecimal getAmount() {
        return amount;
    }

    public BigDecimal getTenderedAmount() {
        return tenderedAmount;
    }

    public BigDecimal getChangeAmount() {
        return changeAmount;
    }

    public BigDecimal getRefundedAmount() {
        return refundedAmount;
    }

    public String getCustomerPhone() {
        return customerPhone;
    }

    public String getProviderReference() {
        return providerReference;
    }

    public String getProviderCaptureReference() {
        return providerCaptureReference;
    }

    public String getProviderReceipt() {
        return providerReceipt;
    }

    public String getRedirectUrl() {
        return redirectUrl;
    }

    public String getFailureReason() {
        return failureReason;
    }

    public Instant getCreatedAt() {
        return createdAt;
    }

    public Instant getUpdatedAt() {
        return updatedAt;
    }

    public Instant getCapturedAt() {
        return capturedAt;
    }
}
