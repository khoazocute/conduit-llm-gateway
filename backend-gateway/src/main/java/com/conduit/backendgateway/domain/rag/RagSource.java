package com.conduit.backendgateway.domain.rag;

import com.fasterxml.jackson.annotation.JsonProperty;

/**
 * Mot doan truy hoi da duoc dua vao cau tra loi (messages.rag_sources, V7). Chi luu dinh danh + khoang cach,
 * khong luu noi dung doan. distance: vector = khoang cach cosine, graph = 1/(1+diem), hybrid = 1 - rrf/rrfMax.
 */
public record RagSource(
        @JsonProperty("source_file") String sourceFile,
        @JsonProperty("chunk_index") Integer chunkIndex,
        Double distance) {
}
