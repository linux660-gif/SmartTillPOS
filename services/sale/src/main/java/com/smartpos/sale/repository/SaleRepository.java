
package com.smartpos.sale.repository;
import org.springframework.data.jpa.repository.JpaRepository;
import com.smartpos.sale.model.Sale;
import org.springframework.stereotype.Repository;

@Repository
public interface SaleRepository extends JpaRepository<Sale,Long> {
    
}
