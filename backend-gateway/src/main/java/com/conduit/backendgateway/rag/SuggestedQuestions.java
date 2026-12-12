package com.conduit.backendgateway.rag;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;
import java.util.List;

/** Ket qua ai-service POST /suggest-questions (H5). */
@JsonIgnoreProperties(ignoreUnknown = true)
public record SuggestedQuestions(
        List<String> questions,
        String model,
        @JsonProperty("prompt_tokens") Integer promptTokens,
        @JsonProperty("completion_tokens") Integer completionTokens) {
}
