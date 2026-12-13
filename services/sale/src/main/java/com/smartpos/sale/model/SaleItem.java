
package com.smartpos.sale.model;
import jakarta.persistence.*;
import java.math.BigDecimal;

@Entity
public class SaleItem {
    @Id
    @GeneratedValue(strategy=GenerationType.IDENTITY)
    private  Long id;
    
    private Long productId;
    private String productName;
    private int quantity;
    private BigDecimal price;
    private BigDecimal subTotal;
    
    public SaleItem(){
        
    }
    public SaleItem(Long productId,String productName,int quantity,
            BigDecimal price,BigDecimal subtotal){
        this.productId=productId;
        this.productName=productName;
        this.quantity=quantity;
        this.subTotal=subtotal;
        this.price=price;
    }
    public Long getId(){
        return id;
    }        
    public void setId(Long id){
        this.id=id;
    }
   public Long getProductId(){
       return productId;
   }
   public void setProductId(Long productId){
       this.productId=productId;
   }
   public String getProductName(){
       return productName;
   }
   public void setProductName(String productName){
       this.productName=productName;
   }
   public int getQuantity(){
       return quantity;
   }
   public void setQuantity(int quantity){
       this.quantity=quantity;
   }
   public BigDecimal getPrice(){
       return price;
   }
   public void setPrice(BigDecimal price){
       this.price=price;
   }
   public BigDecimal getSubTotal(){
       return subTotal;
   }
   public void setSubTotal(BigDecimal subtotal){
       this.subTotal=subtotal;
   }
}
