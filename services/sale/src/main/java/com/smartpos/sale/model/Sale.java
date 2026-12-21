
package com.smartpos.sale.model;
import java.math.BigDecimal;
import jakarta.persistence.*;
import java.util.List;
import java.time.LocalDateTime;

@Entity
@Table(name="sale")
public class Sale {
    @Id
    @GeneratedValue(strategy=GenerationType.IDENTITY)
    private Long id;
    
    private String customerName;
    private BigDecimal totalAmount;
    private String paymentMethod;
    private LocalDateTime saleDate;
    private BigDecimal amountPaid; 
    private BigDecimal changeAmount;
    private BigDecimal discountPercent=BigDecimal.ZERO;
    private BigDecimal discountAmount=BigDecimal.ZERO;
    
    
    @OneToMany(mappedBy="sale",cascade=CascadeType.ALL,orphanRemoval=true)
    private List<SaleItem>items;
    
    public Sale(){
        
    }
    
    public Sale(String customerName,BigDecimal totalAmount,
            String paymentMethod,LocalDateTime saleDate){
        this.customerName=customerName;
        this.totalAmount=totalAmount;
        this.paymentMethod=paymentMethod;
        this.saleDate=saleDate;
    }
    
    public Long getId(){
        return id;
    }
    public void setId(Long id){
        this.id=id;
    }
    public String getCustomerName(){
        return customerName;
    }
    public void setCustomerName(String customerName){
        this.customerName=customerName;
    }
    
    public String getPaymentMethod(){
        return paymentMethod;
    }
    public void setPaymentMethod(String paymentMethod){
        this.paymentMethod=paymentMethod;
    }
    public BigDecimal getTotalAmount(){
        return totalAmount;
    }
    public void setTotalAmount(BigDecimal totalAmount){
        this.totalAmount=totalAmount;
    }
    public LocalDateTime getSaleDate(){
        return saleDate;       
    }
    public void setSaleDate(LocalDateTime saleDate){
        this.saleDate=saleDate;
    }
    
    public List<SaleItem>getItems(){
        return items;
    }
    public void setItems(List<SaleItem>items){
        this.items=items;
    }
    public BigDecimal getAmountPaid(){
        return amountPaid;
    }
    public void setAmountPaid(BigDecimal amountPaid){
        this.amountPaid=amountPaid;
    }
    public BigDecimal getChangeAmount(){
        return changeAmount;
    }
    public void setChangeAmount(BigDecimal changeAmount){
        this.changeAmount=changeAmount;
    }
    public BigDecimal getDiscountPercent(){
        return discountPercent;
    }
    public void setDiscountPercent(BigDecimal discountPercent){
        this.discountPercent=discountPercent;
    }
    public BigDecimal getDiscountAmount(){
        return discountAmount;
    }
    public void setDiscountAmount(BigDecimal discountAmount){
        this.discountAmount=discountAmount;
    }
}
