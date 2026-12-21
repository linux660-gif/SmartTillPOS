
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
import java.time.LocalDate;
import java.util.HashMap;
import java.util.Map;

@Service
public class SaleService {
    @Autowired
    private SaleRepository saleRepository;
    
    @Autowired
    private ProductRepository productRepository;
    
    public Sale createSale(Sale sale){
        BigDecimal total=BigDecimal.ZERO;

              if(sale.getItems()==null||sale.getItems().isEmpty()){
            throw new RuntimeException("Sale must have at least one item");
        }
         if(sale.getDiscountPercent() !=null&&(sale.getDiscountPercent().compareTo(BigDecimal.ZERO)<0||sale.getDiscountPercent().compareTo(BigDecimal.valueOf(100))>0)){
             throw new RuntimeException("Discount percent must be between 0 and 100");
         } 
        for(SaleItem item:sale.getItems()){
                  if(item.getQuantity()<=0){
            throw new RuntimeException("Quantity must be greater than 0");
        }
            
            product p=productRepository.findById(item.getProductId()).orElseThrow(()->new RuntimeException("Product not found:"+item.getProductId()));
            if(p==null){
                continue;
            }
            
            item.setPrice(p.getSellingPrice());
            item.setProductName(p.getProductName());
            
        
         total=total.add(item.getPrice().multiply(BigDecimal.valueOf(item.getQuantity())));
            
            
            p.setQuantity(p.getQuantity()-item.getQuantity());
            productRepository.save(p);
        }
  
        
        BigDecimal discountPercent=sale.getDiscountPercent();
        if(discountPercent==null){
            discountPercent=BigDecimal.ZERO;
        }
        BigDecimal discountAmount=total.multiply(discountPercent).divide(BigDecimal.valueOf(100));
        BigDecimal finalTotal=total.subtract(discountAmount);
        
       sale.setTotalAmount(finalTotal);
       sale.setDiscountPercent(discountPercent);
       sale.setDiscountAmount(discountAmount);
       sale.setSaleDate(LocalDateTime.now());
       return saleRepository.save(sale);
        
    }
    public List<Sale>getAllSales(){
        return saleRepository.findAll();
    }
    public Sale getSaleById(Long id){
        return saleRepository.findById(id).orElse(null);
    }
    public Map<String,Object>getTodayReport(){
        LocalDateTime start=LocalDate.now().atStartOfDay();
        LocalDateTime end=LocalDate.now().atTime(23,59,59);
        
        List<Sale>todaySales=saleRepository.findBySaleDateBetween(start,end);
        BigDecimal totalRevenue=BigDecimal.ZERO;
        BigDecimal totalDiscount=BigDecimal.ZERO;
        
        for(Sale s:todaySales){
            totalRevenue=totalRevenue.add(s.getTotalAmount());
            if(s.getDiscountAmount() !=null){
            totalDiscount=totalDiscount.add(s.getDiscountAmount());
        }
        }
        Map<String,Object>report=new HashMap<>();
        report.put("date",LocalDate.now().toString());
        report.put("numberofsales",todaySales.size());
        report.put("totalRevenue",totalRevenue);
        report.put("totalDiscountGiven",totalDiscount);
        report.put("sales",todaySales);
        return report;
    }
    public Map<String,Object>getReportByDate(LocalDate date){
        LocalDateTime start=date.atStartOfDay();
        LocalDateTime end=date.atTime(23,59,59);
        
        List<Sale>sales=saleRepository.findBySaleDateBetween(start, end);
        BigDecimal totalRevenue=BigDecimal.ZERO;
        BigDecimal totalDiscount=BigDecimal.ZERO;
        
        for(Sale s:sales){
            totalRevenue=totalRevenue.add(s.getTotalAmount());if(s.getDiscountAmount()!=null){
                totalDiscount=totalDiscount.add(s.getDiscountAmount());
            }
        }
        Map<String,Object>report=new HashMap<>();
        report.put("date",date.toString());
        report.put("numberOfSales",sales.size());
        report.put("totalRevenue",totalRevenue);
        report.put("totalDiscountGiven",totalDiscount);
        report.put("sales", sales);
        return report;
    }
    
    public Sale addItem(Long saleId,Long productId,int quantity){
        Sale sale=saleRepository.findById(saleId).orElseThrow(()->new RuntimeException("sale not found"));
        product product=productRepository.findById(productId).orElseThrow(()->new RuntimeException("Product not found"));
        
        
        if(product.getQuantity()<quantity){
            throw new RuntimeException("Not enough stock for"+product.getProductName()+"Available"+product.getQuantity());
        }
        SaleItem item=new SaleItem();
        item.setProductId(productId);
        item.setProductName(product.getProductName());
        item.setQuantity(quantity);
        item.setPrice(product.getSellingPrice());
        item.setSale(sale);
        
        sale.getItems().add(item);
        
        BigDecimal itemTotal=item.getPrice().multiply(BigDecimal.valueOf(quantity));
        sale.setTotalAmount(sale.getTotalAmount().add(itemTotal));
        
        product.setQuantity(product.getQuantity()-quantity);
        productRepository.save(product);
        return saleRepository.save(sale);
        
    }
    
    public Sale removeItem(Long saleId,Long productId){
        Sale sale=saleRepository.findById(saleId).orElse(null);
        if(sale==null){
            return null;
        }
        SaleItem itemToRemove=null;
      for(SaleItem item:sale.getItems()){
          if(item.getProductId().equals(productId)){
              itemToRemove=item;
              break;
          }
      }
      if(itemToRemove==null){
          return sale;
      }
 
        product product=productRepository.findById(productId).orElse(null);
        if(product!=null){
            product.setQuantity(product.getQuantity()+itemToRemove.getQuantity());
            productRepository.save(product);
        }
      
        BigDecimal itemTotal=itemToRemove.getPrice().multiply(BigDecimal.valueOf(itemToRemove.getQuantity()));
        sale.setTotalAmount(sale.getTotalAmount().subtract(itemTotal));
        
        sale.getItems().remove(itemToRemove);
        return saleRepository.save(sale);
    }
    public Sale paySale(Long saleId,BigDecimal amountPaid){
        Sale sale=saleRepository.findById(saleId).orElseThrow(()->new RuntimeException("Sale not found"));
        
        if(amountPaid.compareTo(sale.getTotalAmount())<0){
            throw new RuntimeException("Insufficient.Total="+sale.getTotalAmount());
              }
        sale.setAmountPaid(amountPaid);
        sale.setChangeAmount(amountPaid.subtract(sale.getTotalAmount()));
        return saleRepository.save(sale);
    }
    public void cancelSale(Long saleId){
        Sale sale=saleRepository.findById(saleId).orElseThrow(()->new RuntimeException("Sale not found!"));
        for(SaleItem item:sale.getItems()){
            product product=productRepository.findById(item.getProductId()).orElse(null);
            if (product!=null){
                product.setQuantity(product.getQuantity()+item.getQuantity());
                productRepository.save(product);
            }
        }
     
         saleRepository.delete(sale);
    }
    public String getReceipt(Long saleId){
        Sale sale=saleRepository.findById(saleId).orElseThrow(()->new RuntimeException("Sale not found"));
        
        StringBuilder receipt=new StringBuilder();
        receipt.append("===SmartTillPOS Receipt===\n");
        receipt.append("Sale ID:").append(sale.getId()).append("\n");
        receipt.append("Customer:").append(sale.getCustomerName()).append("\n");
        receipt.append("---------------------------\n");
       return receipt.toString();
    }
   
}
