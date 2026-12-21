
package com.smartpos.sale.repository;
import org.springframework.data.jpa.repository.JpaRepository;
import com.smartpos.sale.model.Sale;
import org.springframework.stereotype.Repository;
import java.time.LocalDateTime;
import java.util.List;

@Repository
public interface SaleRepository extends JpaRepository<Sale,Long> {
    List<Sale>findBySaleDateBetween(LocalDateTime start,LocalDateTime end);
    
}
