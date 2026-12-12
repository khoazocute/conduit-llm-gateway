package com.conduit.backendgateway.dto.conversation;

import com.fasterxml.jackson.annotation.JsonProperty;
import jakarta.validation.constraints.NotBlank;

/** web_search = true (H5): nguoi dung bam "Tim tren web" sau cau tu choi; agent phai bat module web_search. */
public record SendMessageRequest(
        @NotBlank String content,
        @JsonProperty("web_search") Boolean webSearch) {
}
