package com.smartpos.payment.repository;

import com.smartpos.payment.domain.Refund;
import com.smartpos.payment.dto.RefundTotal;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.time.Instant;
import java.util.List;
import java.util.UUID;

public interface RefundRepository extends JpaRepository<Refund, UUID> {

    List<Refund> findByPaymentIdOrderByCreatedAtAsc(UUID paymentId);

    @Query("""
            select new com.smartpos.payment.dto.RefundTotal(s.method, count(r), sum(r.amount))
            from Refund r join r.split s
            where r.createdAt >= :from and r.createdAt < :to
            group by s.method
            """)
    List<RefundTotal> refundTotals(@Param("from") Instant from, @Param("to") Instant to);
}
