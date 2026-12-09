package com.conduit.backendgateway.dto.memory;

import com.conduit.backendgateway.repository.UserAgentMemoryRepository.Memory;
import com.fasterxml.jackson.annotation.JsonProperty;
import java.time.Instant;
import java.util.UUID;

/** K2: mot muc "Agent nho gi ve ban" (khong tra embedding). */
public record MemoryResponse(
        UUID id,
        String content,
        @JsonProperty("created_at") Instant createdAt,
        @JsonProperty("updated_at") Instant updatedAt) {

    public static MemoryResponse from(Memory m) {
        return new MemoryResponse(m.id(), m.content(), m.createdAt(), m.updatedAt());
    }
}
