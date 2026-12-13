
package com.smartpos.sale.controller;
import com.smartpos.sale.model.Sale;
import com.smartpos.sale.service.SaleService;
import org.springframework.web.bind.annotation.*;
import org.springframework.beans.factory.annotation.Autowired;
import java.util.List;

@RestController
@RequestMapping("/sale")
@CrossOrigin(origins="*")
public class SaleController {
    @Autowired
    private SaleService saleService;
    
    @PostMapping
    public Sale createSale(@RequestBody Sale sale){
        return saleService.createSale(sale);
    }
    @GetMapping
    public List<Sale>getAllSales(){
        return saleService.getAllSales();
    }
    @GetMapping("/{id}")
    public Sale getSaleById(@PathVariable Long id){
        return saleService.getSaleById(id);
    }
    
}
