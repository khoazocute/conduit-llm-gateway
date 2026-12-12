package com.conduit.backendgateway.exception;

// K4: xoa phan do thi (ai-service/Neo4j) hoac file goc (kho S3) loi -> 502. Dong knowledge_bases van con
// nen creator bam xoa lai duoc; moi buoc xoa deu idempotent.
public class KnowledgeFileDeleteException extends RuntimeException {
    public KnowledgeFileDeleteException(String message, Throwable cause) {
        super(message, cause);
    }
}
