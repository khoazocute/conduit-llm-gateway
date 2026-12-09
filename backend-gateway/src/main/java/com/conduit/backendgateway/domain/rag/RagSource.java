package com.conduit.backendgateway.domain.rag;

import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.annotation.JsonProperty;

/**
 * Mot doan truy hoi da duoc dua vao cau tra loi (messages.rag_sources, V7). Chi luu dinh danh + khoang cach,
 * khong luu noi dung doan. distance: vector = khoang cach cosine, graph = 1/(1+diem), hybrid = 1 - rrf/rrfMax.
 */
public record RagSource(
        @JsonProperty("source_file") String sourceFile,
        @JsonProperty("chunk_index") Integer chunkIndex,
        Double distance,
        @JsonInclude(JsonInclude.Include.NON_NULL) String origin) {

    /** K3: doan tu file nguoi dung dinh kem trong hoi thoai. null = tai lieu cua agent (nhu truoc K3). */
    public static final String ORIGIN_CONVERSATION = "conversation";

    public RagSource(String sourceFile, Integer chunkIndex, Double distance) {
        this(sourceFile, chunkIndex, distance, null);
    }
}
