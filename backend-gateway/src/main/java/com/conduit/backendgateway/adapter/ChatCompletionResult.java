package com.conduit.backendgateway.adapter;

import java.util.List;

/** citations/searchCalls chi co o luot web search (H5); luot thuong = rong / 0. */
public record ChatCompletionResult(
        String content,
        String model,
        Integer tokenInput,
        Integer tokenOutput,
        int latencyMs,
        List<WebCitation> citations,
        int searchCalls) {

    public ChatCompletionResult(String content, String model, Integer tokenInput, Integer tokenOutput, int latencyMs) {
        this(content, model, tokenInput, tokenOutput, latencyMs, List.of(), 0);
    }
}
