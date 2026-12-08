package com.conduit.backendgateway.domain.rag;

import com.fasterxml.jackson.annotation.JsonProperty;
import java.util.List;
import java.util.Map;

/**
 * Cau hinh RAG cua mot agent, luu nguyen khoi vao cot jsonb agents.rag_config (Flyway V4).
 * Gia tri luon da qua AgentRagConfigService.normalize(): kb_type/method hop le, pipeline du
 * cac module cua RagConfigOptions.PIPELINE_STEPS, theo thu tu creator chon (da kiem luat thu tu).
 */
public record RagConfig(
        @JsonProperty("kb_type") KbType kbType,
        Chunking chunking,
        @JsonProperty("top_k") Integer topK,
        List<PipelineStep> pipeline) {

    public record Chunking(String method, Map<String, Object> params) {
    }

    /**
     * params: tham so cua module (co the null o dong luu truoc 07/12 hoac module khong co tham so).
     * Hai tham so dau cua constructor cu van dung duoc.
     */
    public record PipelineStep(String step, boolean enabled, Map<String, Object> params) {
        public PipelineStep(String step, boolean enabled) {
            this(step, enabled, null);
        }

        /** Gia tri tham so, hoac null khi khong dat. */
        public Object param(String key) {
            return params == null ? null : params.get(key);
        }
    }
}
