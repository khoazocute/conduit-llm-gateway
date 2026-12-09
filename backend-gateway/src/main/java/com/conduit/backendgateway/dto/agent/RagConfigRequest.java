package com.conduit.backendgateway.dto.agent;

import com.fasterxml.jackson.annotation.JsonProperty;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import java.util.List;
import java.util.Map;

/**
 * Body cua PUT /agents/{id}/rag-config. kb_type/method/step de kieu String (khong phai enum) de
 * gia tri sai thanh 400 co thong bao ro rang thay vi loi doc JSON; kiem tra gia tri nam o
 * AgentRagConfigService. Khong co truong index: index la cau hinh cap he thong.
 */
public record RagConfigRequest(
        @NotBlank @JsonProperty("kb_type") String kbType,
        @NotNull @Valid Chunking chunking,
        @JsonProperty("top_k") Integer topK,
        List<@Valid @NotNull PipelineStep> pipeline) {

    public record Chunking(@NotBlank String method, Map<String, Object> params) {
    }

    public record PipelineStep(@NotBlank String step, @NotNull Boolean enabled, Map<String, Object> params) {
        public PipelineStep(String step, Boolean enabled) {
            this(step, enabled, null);
        }
    }
}
