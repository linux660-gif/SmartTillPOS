
package com.smartpos.sale.controller;
import com.smartpos.sale.model.product;
import com.smartpos.sale.service.ProductService;
import org.springframework.web.bind.annotation.*;
import java.util.List;

@RestController
@RequestMapping("/product")
public class ProductController {
    private final ProductService productService;
    
    public ProductController(ProductService productService){
        this.productService=productService;
      }
    
    @GetMapping
    public List<product>getAllProducts(){
        return productService.getAllProducts();
    }
    @GetMapping("/{id}")
    public product getProductId(@PathVariable Long id){
        return productService.getProductById(id);    
    }
    @PostMapping
    public product createProduct(@RequestBody product product){
        return productService.createProduct(product);
    }
    @PutMapping("/{id}")
    public product updateProduct(@PathVariable Long id,@RequestBody product product){
      return productService.updateProduct(id,product);  
    }
    @DeleteMapping("/{id}")
    public void deleteProduct(@PathVariable Long id){
        productService.deleteProduct(id);
    }
}
    
    

