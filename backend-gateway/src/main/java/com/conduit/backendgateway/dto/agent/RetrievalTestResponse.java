package com.conduit.backendgateway.dto.agent;

import com.fasterxml.jackson.annotation.JsonProperty;
import java.util.List;

/**
 * Kết quả thử truy hồi. distance: nhỏ hơn = gần câu hỏi hơn (vector: khoảng cách cosine; graph: 1/(1+điểm)).
 * Không gọi LLM, không trừ credit, không lưu tin nhắn.
 */
public record RetrievalTestResponse(
        @JsonProperty("kb_type") String kbType,
        @JsonProperty("top_k") int topK,
        List<Hit> hits) {

    public record Hit(
            @JsonProperty("source_file") String sourceFile,
            @JsonProperty("chunk_index") Integer chunkIndex,
            Double distance,
            String text) {
    }
}
