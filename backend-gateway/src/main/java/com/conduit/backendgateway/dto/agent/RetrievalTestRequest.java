package com.conduit.backendgateway.dto.agent;

import com.fasterxml.jackson.annotation.JsonProperty;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

/**
 * Body cua POST /agents/{id}/rag-config/retrieval-test (học từ trang "Retrieval Testing" của Dify):
 * creator gõ một câu hỏi, xem các đoạn tài liệu sẽ được lấy. top_k bỏ trống = lấy theo cấu hình RAG của agent.
 */
public record RetrievalTestRequest(
        @NotBlank @Size(max = 500) String question,
        @Min(1) @Max(20) @JsonProperty("top_k") Integer topK) {
}
