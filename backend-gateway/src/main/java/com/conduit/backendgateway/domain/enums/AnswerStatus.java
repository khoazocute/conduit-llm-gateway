package com.conduit.backendgateway.domain.enums;

/**
 * Trang thai cau tra loi RAG (messages.answer_status, V15). UNKNOWN = model duoc yeu cau ghi trang thai nhung thieu
 * hoac sai dinh dang - KHONG duoc coi la ANSWERED.
 */
public enum AnswerStatus {
    ANSWERED,
    PARTIAL,
    INSUFFICIENT_EVIDENCE,
    UNKNOWN
}
