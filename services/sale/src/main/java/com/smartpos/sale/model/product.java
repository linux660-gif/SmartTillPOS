
package com.smartpos.sale.model;
import jakarta.persistence.*;
import java.math.BigDecimal;

@Entity
@Table(name="products")
public class product {
    
    @Id
    @GeneratedValue(strategy=GenerationType.IDENTITY)
    private Long id;
    private String ProductName;
    private String description;
    private BigDecimal SellingPrice;
    private int quantity;
    private String category;
    private BigDecimal BuyingPrice;
    
    @Column(unique=true)
    private String barcode;
    
    public product(){
        
    }

    //getters and setters
    
    public Long getId(){
        return id;
    }
    public void setId(Long id){
        this.id=id;
    }
    public String getProductName(){
        return ProductName;
    }
    public void setProductName(String productName){
        this.ProductName=productName;
    }
    public String getDescription(){
        return description;
    }
    public void setDescription(String description){
        this.description=description;
    }
    public String getCategory(){
        return category;
    }
    public void setCategory(String category){
        this.category=category;
    }
    public BigDecimal getSellingPrice(){
        return SellingPrice;
    }
    public void setSellingPrice(BigDecimal sellingprice){
        this.SellingPrice=sellingprice;
    }
    public BigDecimal getBuyingPrice(){
        return BuyingPrice;
    }
    public void setBuyingPrice(BigDecimal buyingprice){
        this.BuyingPrice=buyingprice;
    }
    public int getQuantity(){
        return quantity;        
    }
    public void setQuantity(int quantity){
        this.quantity=quantity;
    }
    public String getBarcode(){
        return barcode;
    }
    public void setBarcode(String barcode){
        this.barcode=barcode;
    }
}
