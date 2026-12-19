package com.smartpos.payment.repository;

import com.smartpos.payment.domain.Payment;
import com.smartpos.payment.domain.PaymentStatus;
import com.smartpos.payment.domain.ReferenceType;
import jakarta.persistence.LockModeType;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

public interface PaymentRepository extends JpaRepository<Payment, UUID> {

    Optional<Payment> findByIdempotencyKey(String idempotencyKey);

    List<Payment> findByReferenceTypeAndReferenceIdOrderByCreatedAtDesc(ReferenceType referenceType, UUID referenceId);

    List<Payment> findByStatusAndCreatedAtBefore(PaymentStatus status, Instant cutoff);

    /** Locks the payment row so that two callbacks, or a callback and a cancel, cannot settle it twice. */
    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select p from Payment p where p.id = :id")
    Optional<Payment> findByIdForUpdate(@Param("id") UUID id);
}
