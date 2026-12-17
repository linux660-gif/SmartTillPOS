package com.smartpos.payment.repository;

import com.smartpos.payment.domain.PaymentSplit;
import com.smartpos.payment.domain.SplitStatus;
import com.smartpos.payment.dto.CaptureTotal;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

public interface PaymentSplitRepository extends JpaRepository<PaymentSplit, UUID> {

    Optional<PaymentSplit> findByProviderReference(String providerReference);

    long countByStatus(SplitStatus status);

    @Query("""
            select new com.smartpos.payment.dto.CaptureTotal(p.direction, s.method, count(s), sum(s.amount))
            from PaymentSplit s join s.payment p
            where s.status = com.smartpos.payment.domain.SplitStatus.CAPTURED
              and s.capturedAt >= :from and s.capturedAt < :to
            group by p.direction, s.method
            """)
    List<CaptureTotal> captureTotals(@Param("from") Instant from, @Param("to") Instant to);
}
