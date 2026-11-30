package com.conduit.backendgateway.rag;

import com.conduit.backendgateway.repository.KnowledgeBaseRepository.RetrievedChunk;
import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;
import java.util.List;

/** Ket qua ai-service POST /graph/query (TASK-78): cung dang voi truy hoi vector (RetrievedChunk). */
@JsonIgnoreProperties(ignoreUnknown = true)
public record GraphQueryResult(List<Chunk> chunks) {

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record Chunk(
            @JsonProperty("chunk_text") String chunkText,
            @JsonProperty("source_file") String sourceFile,
            @JsonProperty("chunk_index") Integer chunkIndex,
            Double distance) implements RetrievedChunk {

        @Override
        public String getChunkText() {
            return chunkText;
        }

        @Override
        public String getSourceFile() {
            return sourceFile;
        }

        @Override
        public Integer getChunkIndex() {
            return chunkIndex;
        }

        @Override
        public Double getDistance() {
            return distance;
        }
    }
}
