
package com.smartpos.sale.repository;
import org.springframework.data.jpa.repository.JpaRepository;
import com.smartpos.sale.model.product;
import org.springframework.stereotype.Repository;

@Repository
public interface ProductRepository extends JpaRepository<product,Long> {
    
}
