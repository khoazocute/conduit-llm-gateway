package com.conduit.backendgateway.exception;

/** H5: gui web_search=true cho agent khong bat module web_search. */
public class WebSearchNotAvailableException extends RuntimeException {
    public WebSearchNotAvailableException(String message) {
        super(message);
    }
}
