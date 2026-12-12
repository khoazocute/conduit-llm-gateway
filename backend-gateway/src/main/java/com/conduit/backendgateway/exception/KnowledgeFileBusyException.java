package com.conduit.backendgateway.exception;

// K4: file kien thuc dang nap (processing) -> chua xoa duoc, 409. Xoa luc nay se chay dua voi luong nap nen:
// luong do co the ghi kb_chunks/do thi SAU khi da xoa, de lai du lieu mo coi.
public class KnowledgeFileBusyException extends RuntimeException {
    public KnowledgeFileBusyException(String message) {
        super(message);
    }
}
