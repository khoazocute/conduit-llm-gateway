package com.conduit.backendgateway.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import com.conduit.backendgateway.rag.AiServiceClient;
import com.conduit.backendgateway.rag.GraphQueryResult;
import com.conduit.backendgateway.repository.KnowledgeBaseRepository.RetrievedChunk;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.util.List;
import java.util.UUID;
import org.junit.jupiter.api.Test;

/** TASK-78: truy hoi do thi qua ai-service. Khong goi API: ai-service la mock. */
class GraphRetrievalServiceTest {

    private final AiServiceClient aiServiceClient = mock(AiServiceClient.class);
    private final GraphRetrievalService service = new GraphRetrievalService(aiServiceClient, 4);
    private final UUID agentId = UUID.randomUUID();

    private static GraphQueryResult.Chunk chunk(String text, String file, int index) {
        return new GraphQueryResult.Chunk(text, file, index, 0.33);
    }

    @Test
    void queriesTheGraphOfTheConversationsAgentWithTheConfiguredTopK() {
        when(aiServiceClient.graphQuery(agentId, "hoc phi?", 7))
                .thenReturn(new GraphQueryResult(List.of(chunk("UIT thu hoc phi", "a.txt", 0))));

        List<RetrievedChunk> chunks = service.retrieve(agentId, "hoc phi?", 7);

        assertThat(chunks).hasSize(1);
        assertThat(chunks.get(0).getChunkText()).isEqualTo("UIT thu hoc phi");
        assertThat(chunks.get(0).getSourceFile()).isEqualTo("a.txt");
        assertThat(chunks.get(0).getChunkIndex()).isZero();
        verify(aiServiceClient).graphQuery(agentId, "hoc phi?", 7);
    }

    @Test
    void usesTheGlobalTopKWhenTheAgentHasNone() {
        when(aiServiceClient.graphQuery(agentId, "x", 4)).thenReturn(new GraphQueryResult(List.of()));

        assertThat(service.retrieve(agentId, "x", null)).isEmpty();

        verify(aiServiceClient).graphQuery(agentId, "x", 4);
    }

    @Test
    void failuresAndEmptyInputsGiveNoContextWithoutBreakingTheChat() {
        when(aiServiceClient.graphQuery(any(), anyString(), anyInt())).thenThrow(new IllegalStateException("503"));
        assertThat(service.retrieve(agentId, "x", 5)).isEmpty();

        assertThat(service.retrieve(null, "x", 5)).isEmpty();
        assertThat(service.retrieve(agentId, "  ", 5)).isEmpty();
        assertThat(service.retrieve(agentId, null, 5)).isEmpty();
        assertThat(service.retrieve(agentId, "x", 0)).isEmpty();
        // Chi lan dau (that bai) moi goi ai-service; cac dau vao rong khong goi.
        verify(aiServiceClient, times(1)).graphQuery(any(), anyString(), anyInt());
    }

    @Test
    void blankChunksAreDropped() {
        when(aiServiceClient.graphQuery(agentId, "x", 5)).thenReturn(
                new GraphQueryResult(List.of(chunk("  ", "a.txt", 0), chunk("co noi dung", "a.txt", 1))));

        assertThat(service.retrieve(agentId, "x", 5)).extracting(RetrievedChunk::getChunkIndex).containsExactly(1);
    }

    @Test
    void aiServiceJsonMapsToChunks() throws Exception {
        String json = "{\"chunks\":[{\"chunk_text\":\"t\",\"source_file\":\"a.txt\",\"chunk_index\":2,"
                + "\"distance\":0.33,\"extra\":1}]}";

        GraphQueryResult result = new ObjectMapper().readValue(json, GraphQueryResult.class);

        assertThat(result.chunks()).hasSize(1);
        assertThat(result.chunks().get(0).getChunkText()).isEqualTo("t");
        assertThat(result.chunks().get(0).getSourceFile()).isEqualTo("a.txt");
        assertThat(result.chunks().get(0).getChunkIndex()).isEqualTo(2);
        assertThat(result.chunks().get(0).getDistance()).isEqualTo(0.33);
    }
}
