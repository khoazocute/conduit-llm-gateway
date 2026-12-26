package com.conduit.backendgateway.dto.agent;

import com.fasterxml.jackson.annotation.JsonProperty;
import java.util.List;

/**
 * Kết quả thử truy hồi. distance: nhỏ hơn = gần câu hỏi hơn; distance_kind nói rõ là gì:
 * "cosine" (kho vector, kể cả khi bật BM25: thứ tự theo RRF nhưng distance vẫn là cosine thật),
 * "graph" (1/(1+điểm)), "rrf" (kho hybrid vector + graph: 1 - rrf/rrf_max).
 * top_k null khi bước retrieve dùng ngân sách ký tự (context_chars). Không gọi LLM, không trừ credit.
 *
 * K5: mỗi đoạn kèm thứ hạng, tiền tố metadata (tên tài liệu > tiêu đề), heading_path và vị trí trong văn bản đã
 * chuẩn hóa (start_char, end_char). Các trường này null với đoạn nạp trước V17 hoặc đoạn từ đồ thị.
 */
public record RetrievalTestResponse(
        @JsonProperty("kb_type") String kbType,
        @JsonProperty("top_k") Integer topK,
        @JsonProperty("context_chars") Integer contextChars,
        @JsonProperty("distance_kind") String distanceKind,
        List<Hit> hits) {

    public RetrievalTestResponse(String kbType, int topK, List<Hit> hits) {
        this(kbType, topK, null, null, hits);
    }

    public record Hit(
            Integer rank,
            @JsonProperty("source_file") String sourceFile,
            @JsonProperty("chunk_index") Integer chunkIndex,
            Double distance,
            String text,
            String context,
            @JsonProperty("heading_path") List<String> headingPath,
            @JsonProperty("start_char") Integer startChar,
            @JsonProperty("end_char") Integer endChar) {

        public Hit(String sourceFile, Integer chunkIndex, Double distance, String text) {
            this(null, sourceFile, chunkIndex, distance, text, null, null, null, null);
        }
    }
}
