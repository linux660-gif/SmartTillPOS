
package com.smartpos.sale.service;
import com.smartpos.sale.model.product;
import com.smartpos.sale.repository.ProductRepository;
import org.springframework.stereotype.Service;
import java.util.List;

@Service
public class ProductService {
    private final ProductRepository productRepository;
    
    //constructor
    public ProductService(ProductRepository productRepository){
        this.productRepository=productRepository;
    }
    //get all products
    public List<product>getAllProducts(){
        return productRepository.findAll();     
    }
    //get one product by id
    public product getProductById(Long id){
        return productRepository.findById(id).orElse(null);
    }
    //create new product
    public product createProduct(product product){
        return productRepository.save(product);     
    }
    //update product
    public product updateProduct(Long id,product updateProduct){
        product existing=productRepository.findById(id).orElse(null);
        if(existing==null){
            return null;
        }
        existing.setProductName(updateProduct.getProductName());
        existing.setDescription(updateProduct.getDescription());
        existing.setCategory(updateProduct.getCategory());
        existing.setQuantity(updateProduct.getQuantity());
        existing.setSellingPrice(updateProduct.getSellingPrice());
        existing.setBarcode(updateProduct.getBarcode());
        existing.setBuyingPrice(updateProduct.getBuyingPrice());
        return productRepository.save(existing);   
    }
    public void deleteProduct(Long id){
        productRepository.deleteById(id);
    }
}
