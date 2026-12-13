
package com.smartpos.sale.controller;
import com.smartpos.sale.model.Customer;
import com.smartpos.sale.service.CustomerService;
import org.springframework.web.bind.annotation.*;
import java.util.List;

@RestController
@RequestMapping("/customer")
public class CustomerController {
    private final CustomerService customerService;
    
    public CustomerController(CustomerService customerService){
        this.customerService=customerService;
    }
    @PostMapping
    public Customer createCustomer(@RequestBody Customer customer){
        return customerService.saveCustomer(customer);
    }
    @GetMapping
    public List<Customer>getAllCustomer(){
        return customerService.getAllCustomers();
    }
    @GetMapping("/{id}")
    public Customer getCustomerById(@PathVariable Long id){
        return customerService.getCustomerById(id);
    }
    @PutMapping("/{id}")
    public Customer updateCustomer(@PathVariable Long id,@RequestBody Customer customer){
        Customer existingCustomer=customerService.getCustomerById(id);
        
        if(existingCustomer!=null){
            existingCustomer.setName(customer.getName());
            existingCustomer.setPhone(customer.getPhone());
            existingCustomer.setEmail(customer.getEmail());
            
            return customerService.saveCustomer(existingCustomer);
        }
    return null;
    }
    @DeleteMapping("/{id}")
    public void deleteCustomer(@PathVariable Long id){
     customerService.deleteCustomer(id);
    }
    
}
