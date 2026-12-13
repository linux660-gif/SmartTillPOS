
package com.smartpos.sale.repository;
import org.springframework.data.jpa.repository.JpaRepository;
import com.smartpos.sale.model.Customer;

public interface CustomerRepository extends JpaRepository<Customer,Long> {
    
}
