package com.conduit.backendgateway.domain.rag;

import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.annotation.JsonProperty;

/**
 * Mot doan truy hoi da duoc dua vao cau tra loi (messages.rag_sources, V7). Chi luu dinh danh + khoang cach,
 * khong luu noi dung doan. distance: vector = khoang cach cosine, graph = 1/(1+diem), hybrid = 1 - rrf/rrfMax.
 * H5: nguon tu web co origin = "web", url va sourceFile = tieu de trang; chunk_index/distance = null.
 */
public record RagSource(
        @JsonProperty("source_file") String sourceFile,
        @JsonProperty("chunk_index") Integer chunkIndex,
        Double distance,
        @JsonInclude(JsonInclude.Include.NON_NULL) String origin,
        @JsonInclude(JsonInclude.Include.NON_NULL) String url) {

    /** K3: doan tu file nguoi dung dinh kem trong hoi thoai. null = tai lieu cua agent (nhu truoc K3). */
    public static final String ORIGIN_CONVERSATION = "conversation";

    /** H5: nguon la trang web do luot "Tim tren web" trich dan. */
    public static final String ORIGIN_WEB = "web";

    public RagSource(String sourceFile, Integer chunkIndex, Double distance) {
        this(sourceFile, chunkIndex, distance, null, null);
    }

    public RagSource(String sourceFile, Integer chunkIndex, Double distance, String origin) {
        this(sourceFile, chunkIndex, distance, origin, null);
    }

    public static RagSource web(String title, String url) {
        return new RagSource(title == null || title.isBlank() ? url : title, null, null, ORIGIN_WEB, url);
    }
}
