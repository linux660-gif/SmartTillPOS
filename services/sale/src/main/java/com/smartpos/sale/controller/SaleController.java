
package com.smartpos.sale.controller;
import com.smartpos.sale.model.Sale;
import com.smartpos.sale.service.SaleService;
import org.springframework.web.bind.annotation.*;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.format.annotation.DateTimeFormat;
import java.util.List;
import java.math.BigDecimal;
import java.util.Map;
import java.time.LocalDate;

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
    @DeleteMapping("/{SaleId}/items/{productId}")
    public Sale removeItem(@PathVariable Long SaleId,@PathVariable Long productId){
      return saleService.removeItem(SaleId, productId);
    }
    @PostMapping("/saleId/pay")
    public Sale paySale(@PathVariable Long saleId,@RequestParam BigDecimal amountPaid){
        return saleService.paySale(saleId, amountPaid);
    }
    @DeleteMapping("/{saleId}")
    public String cancelSale(@PathVariable Long saleId){
        saleService.cancelSale(saleId);
        return"Sale cancelled and stack restocked";
    }
    @GetMapping("/report/today")
    public Map<String,Object>getTodayReport(){
        return saleService.getTodayReport();
    }
    @GetMapping("/report/date")
    public Map<String,Object>getReportByDate(@RequestParam @DateTimeFormat(iso=DateTimeFormat.ISO.DATE)LocalDate date){
    return saleService.getReportByDate(date);
}
}