
package com.smartpos.sale.service;
import org.springframework.stereotype.Service;
import com.smartpos.sale.model.Sale;
import com.smartpos.sale.repository.SaleRepository;
import com.smartpos.sale.model.SaleItem;
import com .smartpos.sale.model.product;
import com.smartpos.sale.repository.ProductRepository;
import org.springframework.beans.factory.annotation.Autowired;
import java.util.List;
import java.math.BigDecimal;
import java.time.LocalDateTime;

@Service
public class SaleService {
    @Autowired
    private SaleRepository saleRepository;
    
    @Autowired
    private ProductRepository productRepository;
    
    public Sale createSale(Sale sale){
        BigDecimal total=BigDecimal.ZERO;
        
        //loop for saleitem in sale
        for(SaleItem item:sale.getItems()){
            //find product in database
            product p=productRepository.findById(item.getProductId()).orElse(null);
            if(p==null){
                continue;
            }
            //use real price from database
            item.setPrice(p.getSellingPrice());
            item.setProductName(p.getProductName());
            
            //subtotal=price*quantity
            BigDecimal subtotal=p.getSellingPrice().multiply(BigDecimal.valueOf(item.getQuantity()));
            item.setSubTotal(subtotal);
            
            //add to total
            total=total.add(subtotal);
            
            //reduce stock
            p.setQuantity(p.getQuantity()-item.getQuantity());
            productRepository.save(p);
        }
       sale.setTotalAmount(total);
       sale.setSaleDate(LocalDateTime.now());
       return saleRepository.save(sale);
        
    }
    public List<Sale>getAllSales(){
        return saleRepository.findAll();
    }
    public Sale getSaleById(Long id){
        return saleRepository.findById(id).orElse(null);
    }
}
