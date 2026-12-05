package com.smartpos.payment.service;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.util.Base64;



public class MpesaService {

    private static final String TOKEN_URL = "https://sandbox.safaricom.co.ke/oauth/v1/generate?grant_type=client_credentials";
    private static HttpClient client = HttpClient.newHttpClient();
    

    public static String getAccessToken(String clientId, String clientSecret) throws Exception {

        String auth = clientId + ":" + clientSecret;



    }
    
}



public class ApiAuthenticator {
    private static final HttpClient client = HttpClient.newHttpClient();

    public static String getAccessToken(String tokenUrl, String clientId, String clientSecret) throws Exception {
        String auth = clientId + ":" + clientSecret;
        String encodedAuth = Base64.getEncoder().encodeToString(auth.getBytes());

        HttpRequest request = HttpRequest.newBuilder()
                .uri(URI.create(tokenUrl))
                .header("Authorization", "Basic " + encodedAuth)
                .header("Content-Type", "application/x-www-form-urlencoded")
                .POST(HttpRequest.BodyPublishers.ofString("grant_type=client_credentials"))
                .build();

        HttpResponse<String> response = client.send(request, HttpResponse.BodyHandlers.ofString());
        
        // Note: In production, use Jackson or Gson to parse the "access_token" field from response.body()
        return response.body(); 
    }
}

