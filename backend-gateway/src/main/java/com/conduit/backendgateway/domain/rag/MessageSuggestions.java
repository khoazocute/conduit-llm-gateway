package com.conduit.backendgateway.domain.rag;

import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.annotation.JsonProperty;
import java.util.List;

/**
 * H5 (kieu NotebookLM): goi y kem cau tu choi "tai lieu khong co thong tin" (messages.suggestions, V12).
 * webSearchQuery = cau hoi goc de tim tren web (null khi agent tat module web_search); questions = cau hoi goi y
 * ma tai lieu cua agent co the tra loi (co the rong khi sinh goi y loi).
 */
public record MessageSuggestions(
        @JsonProperty("web_search_query") @JsonInclude(JsonInclude.Include.NON_NULL) String webSearchQuery,
        List<String> questions) {
}
