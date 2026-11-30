package com.conduit.backendgateway.domain.rag;

import com.fasterxml.jackson.annotation.JsonProperty;
import java.util.List;
import java.util.Map;

/**
 * Cau hinh RAG cua mot agent, luu nguyen khoi vao cot jsonb agents.rag_config (Flyway V4).
 * Gia tri luon da qua AgentRagConfigService.normalize(): kb_type/method hop le, pipeline du
 * cac buoc theo thu tu co dinh cua RagConfigOptions.PIPELINE_STEPS.
 */
public record RagConfig(
        @JsonProperty("kb_type") KbType kbType,
        Chunking chunking,
        @JsonProperty("top_k") Integer topK,
        List<PipelineStep> pipeline) {

    public record Chunking(String method, Map<String, Object> params) {
    }

    public record PipelineStep(String step, boolean enabled) {
    }
}
