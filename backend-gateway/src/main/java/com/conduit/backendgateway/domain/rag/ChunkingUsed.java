package com.conduit.backendgateway.domain.rag;

import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.annotation.JsonProperty;
import java.util.Map;

/**
 * K4 (Flyway V9, cot jsonb knowledge_bases.chunking_used): cach MOT file da duoc nap, chot luc tai len.
 *
 * <ul>
 *   <li>{@code kbType}: kho da nap. Xoa file dua vao day chu khong dua vao rag_config hien tai, vi creator co the
 *       doi kb_type sau khi tai len (vd. hybrid -> vector) - doc cau hinh moi se bo sot phan do thi trong Neo4j.</li>
 *   <li>{@code requestedMethod}: phuong phap trong rag_config luc tai len ("auto", "fixed", ...). NULL = agent chua
 *       co rag_config, ai-service dung mac dinh cua no.</li>
 *   <li>{@code method}: chunker THAT da chay (auto -> ai-service chon structure/fixed). NULL khi file chua nap xong
 *       hoac nap loi.</li>
 *   <li>{@code params}: tham so trong rag_config (ten phia Conduit: chunk_size, overlap, ...).</li>
 * </ul>
 */
@JsonInclude(JsonInclude.Include.NON_NULL)
public record ChunkingUsed(
        @JsonProperty("kb_type") KbType kbType,
        @JsonProperty("requested_method") String requestedMethod,
        String method,
        Map<String, Object> params) {

    /** Luc tai len: agent co rag_config thi chot theo cau hinh do, khong co thi la kho vector mac dinh. */
    public static ChunkingUsed atUpload(RagConfig config) {
        if (config == null) {
            return new ChunkingUsed(KbType.vector, null, null, Map.of());
        }
        RagConfig.Chunking chunking = config.chunking();
        return new ChunkingUsed(config.kbType(), chunking.method(), null,
                chunking.params() == null ? Map.of() : chunking.params());
    }

    public ChunkingUsed withMethod(String usedMethod) {
        return new ChunkingUsed(kbType, requestedMethod, usedMethod, params);
    }

    /** File co phan nam trong Neo4j khong (graph hoac hybrid) - can graphDelete khi xoa. */
    public boolean hasGraph() {
        return kbType == KbType.graph || kbType == KbType.hybrid;
    }
}
