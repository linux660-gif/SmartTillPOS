
package com.smartpos.sale.controller;
import org.springframework.http.*;
import org.springframework.web.bind.annotation.*;
import java.util.*;
import jakarta.servlet.ServletException;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;
import org.springframework.web.bind.MissingServletRequestParameterException;

@RestControllerAdvice
public class GlobalExceptionHandler {
    @ExceptionHandler(RuntimeException.class)
    public ResponseEntity<Map<String,String>>handleRuntimeException(RuntimeException e){
        Map<String,String>response=new HashMap<>();
        response.put("error",e.getMessage());
        return ResponseEntity.status(HttpStatus.BAD_REQUEST).body(response);
    }
    @ExceptionHandler(MethodArgumentTypeMismatchException.class)
    public ResponseEntity<Map<String,String>>handleInvalidDate(MethodArgumentTypeMismatchException e){
        Map<String,String>response=new HashMap<>();
        response.put("error","Invalid date format.use yyyy-mm-dd,example:2026-12-21");
        return ResponseEntity.status(HttpStatus.BAD_REQUEST).body(response);
    }
    @ExceptionHandler(MissingServletRequestParameterException.class)
    public ResponseEntity<Map<String,String>>handleMissingParam(MissingServletRequestParameterException e){
        Map<String,String>response=new HashMap<>();
        response.put("error","Missing required parameter:"+e.getParameterName());
        return ResponseEntity.status(HttpStatus.BAD_REQUEST).body(response);
    }

}