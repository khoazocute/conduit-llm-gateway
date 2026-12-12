package com.conduit.backendgateway.adapter;

/** searchCalls = so luot tim web da dung cho cau tra loi (H5); luot thuong = 0. */
public record ChatCompletionResult(
        String content,
        String model,
        Integer tokenInput,
        Integer tokenOutput,
        int latencyMs,
        int searchCalls) {

    public ChatCompletionResult(String content, String model, Integer tokenInput, Integer tokenOutput, int latencyMs) {
        this(content, model, tokenInput, tokenOutput, latencyMs, 0);
    }

    /** Noi dung da bo dong trang thai; token (credit) giu nguyen theo usage that cua nha cung cap. */
    public ChatCompletionResult withContent(String newContent) {
        return new ChatCompletionResult(newContent, model, tokenInput, tokenOutput, latencyMs, searchCalls);
    }

    public ChatCompletionResult withSearchCalls(int calls) {
        return new ChatCompletionResult(content, model, tokenInput, tokenOutput, latencyMs, calls);
    }
}
