package com.conduit.backendgateway.rag;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;

/** K1: ket qua ai-service POST /summarize (tom tat cuon chieu). Token chi ghi log, khong tru credit. */
@JsonIgnoreProperties(ignoreUnknown = true)
public record ConversationSummary(
        String summary,
        String model,
        @JsonProperty("prompt_tokens") Integer promptTokens,
        @JsonProperty("completion_tokens") Integer completionTokens) {
}
