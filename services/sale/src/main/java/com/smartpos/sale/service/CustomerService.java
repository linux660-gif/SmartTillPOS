
package com.smartpos.sale.service;
import com.smartpos.sale.model.Customer;
import com.smartpos.sale.repository.CustomerRepository;
import org.springframework.stereotype.Service;
import java.util.List;


@Service
public class CustomerService {
    private final CustomerRepository customerRepository;
    
    public CustomerService(CustomerRepository customerRepository){
        this.customerRepository=customerRepository;
    }
    public Customer saveCustomer(Customer customer){
        return customerRepository.save(customer);
    }       
    public List<Customer>getAllCustomers(){
        return customerRepository.findAll();
    }
    public Customer getCustomerById(Long id){
        return customerRepository.findById(id).orElse(null);
    }
    public void deleteCustomer(Long id){
       customerRepository.deleteById(id);
    }
}
