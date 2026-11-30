package com.conduit.backendgateway.exception;

/** Gia tri cau hinh RAG khong hop le (kb_type, method, step, params...) -> 400. */
public class InvalidRagConfigException extends RuntimeException {
    public InvalidRagConfigException(String message) {
        super(message);
    }
}
