package com.conduit.backendgateway.dto.agent;

import com.fasterxml.jackson.annotation.JsonProperty;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

/**
 * Body cua POST /agents/{id}/rag-config/retrieval-test (học từ trang "Retrieval Testing" của Dify):
 * creator gõ một câu hỏi, xem các đoạn tài liệu sẽ được lấy. top_k bỏ trống = lấy theo cấu hình RAG của agent.
 *
 * <p>K1 (tuần 21/12): giới hạn 500 -> 2000 ký tự. Câu ConditionalQA gồm tình huống + câu hỏi dài tới 697 ký tự;
 * cắt bớt sẽ làm mất tình huống, loại câu thì làm lệch mẫu. Luồng chat không giới hạn độ dài câu hỏi.
 */
public record RetrievalTestRequest(
        @NotBlank @Size(max = RetrievalTestRequest.MAX_QUESTION_CHARS) String question,
        @Min(1) @Max(20) @JsonProperty("top_k") Integer topK) {

    public static final int MAX_QUESTION_CHARS = 2000;
}
