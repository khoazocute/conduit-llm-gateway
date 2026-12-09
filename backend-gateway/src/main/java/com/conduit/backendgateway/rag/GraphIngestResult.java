package com.conduit.backendgateway.rag;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;

/** Ket qua ai-service POST /graph/ingest (TASK-78). Token chi de ghi log chi phi trich quan he. */
@JsonIgnoreProperties(ignoreUnknown = true)
public record GraphIngestResult(
        Integer chunks,
        Integer entities,
        Integer relations,
        @JsonProperty("failed_chunks") Integer failedChunks,
        String model,
        @JsonProperty("prompt_tokens") Integer promptTokens,
        @JsonProperty("completion_tokens") Integer completionTokens,
        @JsonProperty("method_used") String methodUsed) {

    // K4: methodUsed = chunker THAT da chay (khac method gui di khi method = "auto").
    public GraphIngestResult(Integer chunks, Integer entities, Integer relations, Integer failedChunks, String model,
            Integer promptTokens, Integer completionTokens) {
        this(chunks, entities, relations, failedChunks, model, promptTokens, completionTokens, null);
    }
}
