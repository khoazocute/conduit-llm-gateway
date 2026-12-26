package com.conduit.backendgateway.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyBoolean;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.inOrder;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import com.conduit.backendgateway.domain.KnowledgeBase;
import com.conduit.backendgateway.domain.enums.KbStatus;
import com.conduit.backendgateway.rag.AiServiceClient;
import com.conduit.backendgateway.rag.ChunkEmbeddingResult;
import com.conduit.backendgateway.repository.KnowledgeBaseRepository;
import java.util.Collections;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.InOrder;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

/** TASK-57a: buoc chay nen. Moi loi phai dua file ve failed va khong ghi doan nao. */
class KnowledgeBaseIngestionServiceTest {

    private final KnowledgeBaseRepository repository = mock(KnowledgeBaseRepository.class);
    private final AiServiceClient aiServiceClient = mock(AiServiceClient.class);
    private final PlatformTransactionManager transactionManager = mock(PlatformTransactionManager.class);
    private final UUID kbId = UUID.randomUUID();
    private final KnowledgeBase kb = new KnowledgeBase();

    private KnowledgeBaseIngestionService service;

    @BeforeEach
    void setUp() {
        service = new KnowledgeBaseIngestionService(repository, aiServiceClient,
                new TransactionTemplate(transactionManager));
        kb.setId(kbId);
        kb.setStatus(KbStatus.processing);
        when(repository.findById(kbId)).thenReturn(Optional.of(kb));
        when(repository.insertChunk(any(), anyString(), anyInt(), anyString(), any(), any(), any(), any())).thenReturn(1);
    }

    private static List<Double> vector(double value) {
        return Collections.nCopies(KnowledgeBaseIngestionService.EMBEDDING_DIMENSIONS, value);
    }

    @Test
    void chunksAreWrittenInOrderThenFileBecomesReady() {
        when(aiServiceClient.chunkAndEmbed("a.txt", new byte[] {1})).thenReturn(new ChunkEmbeddingResult(
                "text-embedding-3-small", 12, List.of(
                        new ChunkEmbeddingResult.Chunk(0, "doan mot", vector(0.25)),
                        new ChunkEmbeddingResult.Chunk(1, "doan hai", vector(-0.5)))));

        service.process(kbId, "a.txt", new byte[] {1});

        InOrder order = inOrder(repository);
        order.verify(repository).insertChunk(eq(kbId), eq("doan mot"), eq(0), eq(literal(0.25)), any(), any(), any(), any());
        order.verify(repository).insertChunk(eq(kbId), eq("doan hai"), eq(1), eq(literal(-0.5)), any(), any(), any(), any());
        order.verify(repository).save(kb);
        assertThat(kb.getStatus()).isEqualTo(KbStatus.ready);
    }

    @Test
    void aiServiceFailureMarksFileFailedWithoutWritingChunks() {
        when(aiServiceClient.chunkAndEmbed(anyString(), any())).thenThrow(new IllegalStateException("502"));

        service.process(kbId, "a.txt", new byte[] {1});

        verify(repository, never()).insertChunk(any(), anyString(), anyInt(), anyString(), any(), any(), any(), any());
        assertThat(kb.getStatus()).isEqualTo(KbStatus.failed);
    }

    @Test
    void wrongDimensionOrEmptyResultIsRejectedBeforeWriting() {
        for (ChunkEmbeddingResult bad : List.of(
                new ChunkEmbeddingResult("m", 1, List.of(new ChunkEmbeddingResult.Chunk(0, "x", List.of(0.1, 0.2)))),
                new ChunkEmbeddingResult("m", 1, List.of(new ChunkEmbeddingResult.Chunk(0, " ", vector(0.1)))),
                new ChunkEmbeddingResult("m", 0, List.of()))) {
            kb.setStatus(KbStatus.processing);
            when(aiServiceClient.chunkAndEmbed(anyString(), any())).thenReturn(bad);

            service.process(kbId, "a.txt", new byte[] {1});

            assertThat(kb.getStatus()).isEqualTo(KbStatus.failed);
        }
        verify(repository, never()).insertChunk(any(), anyString(), anyInt(), anyString(), any(), any(), any(), any());
    }

    @Test
    void failureHalfwayRollsBackTheTransactionAndMarksFailed() {
        when(aiServiceClient.chunkAndEmbed(anyString(), any())).thenReturn(new ChunkEmbeddingResult("m", 1, List.of(
                new ChunkEmbeddingResult.Chunk(0, "a", vector(0.1)),
                new ChunkEmbeddingResult.Chunk(1, "b", vector(0.1)))));
        when(repository.insertChunk(eq(kbId), eq("b"), eq(1), anyString(), any(), any(), any(), any()))
                .thenThrow(new IllegalStateException("db down"));

        service.process(kbId, "a.txt", new byte[] {1});

        verify(transactionManager).rollback(any());
        assertThat(kb.getStatus()).isEqualTo(KbStatus.failed);
    }

    @Test
    void vectorLiteralUsesPgvectorTextFormatAndRejectsNonFiniteValues() {
        assertThat(KnowledgeBaseIngestionService.toVectorLiteral(List.of(0.5, -1.0, 1.0E-4)))
                .isEqualTo("[0.5,-1.0,1.0E-4]");
        assertThatThrownBy(() -> KnowledgeBaseIngestionService.toVectorLiteral(List.of(Double.NaN)))
                .isInstanceOf(IllegalStateException.class);
    }

    // --- TASK-80/78: nap theo rag_config ---

    private static com.conduit.backendgateway.domain.rag.RagConfig config(
            com.conduit.backendgateway.domain.rag.KbType type, String method, java.util.Map<String, Object> params) {
        return new com.conduit.backendgateway.domain.rag.RagConfig(type,
                new com.conduit.backendgateway.domain.rag.RagConfig.Chunking(method, params), 5, List.of());
    }

    @Test
    void vectorConfigChunksWithTheAgentsMethodAndAiServiceParamNames() {
        when(aiServiceClient.chunkAndEmbed(eq("a.txt"), any(), eq("recursive"), any(), anyBoolean())).thenReturn(
                new ChunkEmbeddingResult("m", 1, List.of(new ChunkEmbeddingResult.Chunk(0, "doan", vector(0.1)))));

        service.process(kbId, "a.txt", new byte[] {1}, config(com.conduit.backendgateway.domain.rag.KbType.vector,
                "recursive", java.util.Map.of("chunk_size", 800, "overlap", 100)));

        verify(aiServiceClient).chunkAndEmbed("a.txt", new byte[] {1}, "recursive",
                java.util.Map.of("size", 800, "overlap", 100), false);
        verify(repository).insertChunk(eq(kbId), eq("doan"), eq(0), anyString(), any(), any(), any(), any());
        assertThat(kb.getStatus()).isEqualTo(KbStatus.ready);
    }

    @Test
    void metadataPrefixIsSentAsItsOwnFlagAndChunkMetadataIsStoredBesideTheOriginalText() {
        // K2b: metadata_prefix khong lot vao tham so chunker; doan luu text goc + tien to, metadata, vi tri rieng.
        when(aiServiceClient.chunkAndEmbed(eq("luat.txt"), any(), eq("structure"), any(), anyBoolean())).thenReturn(
                new ChunkEmbeddingResult("m", 1, List.of(new ChunkEmbeddingResult.Chunk(0, "Lan dat, chiem dat.",
                        vector(0.1), "Luat Dat dai > Chuong II > Dieu 12",
                        java.util.Map.of("heading", "Dieu 12", "heading_path", List.of("Chuong II", "Dieu 12")),
                        120, 139))));

        service.process(kbId, "luat.txt", new byte[] {1}, config(com.conduit.backendgateway.domain.rag.KbType.vector,
                "structure", java.util.Map.of("chunk_size", 500, "metadata_prefix", true)));

        verify(aiServiceClient).chunkAndEmbed("luat.txt", new byte[] {1}, "structure",
                java.util.Map.of("size", 500), true);
        org.mockito.ArgumentCaptor<String> json = org.mockito.ArgumentCaptor.forClass(String.class);
        verify(repository).insertChunk(eq(kbId), eq("Lan dat, chiem dat."), eq(0), anyString(),
                eq("Luat Dat dai > Chuong II > Dieu 12"), json.capture(), eq(120), eq(139));
        assertThat(json.getValue()).contains("\"heading_path\":[\"Chuong II\",\"Dieu 12\"]");
        assertThat(kb.getStatus()).isEqualTo(KbStatus.ready);
    }

    @Test
    void withoutMetadataPrefixTheFlagIsFalseAndMissingMetadataIsStoredAsNull() {
        when(aiServiceClient.chunkAndEmbed(eq("a.txt"), any(), eq("fixed"), any(), anyBoolean())).thenReturn(
                new ChunkEmbeddingResult("m", 1, List.of(new ChunkEmbeddingResult.Chunk(0, "doan", vector(0.1)))));

        service.process(kbId, "a.txt", new byte[] {1}, config(com.conduit.backendgateway.domain.rag.KbType.vector,
                "fixed", java.util.Map.of("chunk_size", 500, "metadata_prefix", false)));

        verify(aiServiceClient).chunkAndEmbed("a.txt", new byte[] {1}, "fixed", java.util.Map.of("size", 500), false);
        verify(repository).insertChunk(eq(kbId), eq("doan"), eq(0), anyString(), org.mockito.ArgumentMatchers.isNull(),
                org.mockito.ArgumentMatchers.isNull(), org.mockito.ArgumentMatchers.isNull(),
                org.mockito.ArgumentMatchers.isNull());
    }

    @Test
    void graphConfigIngestsIntoTheGraphForTheKnowledgeBasesOwnAgentAndWritesNoPgvectorChunks() {
        UUID agentId = UUID.randomUUID();
        kb.setAgentId(agentId);
        when(aiServiceClient.graphIngest(eq("a.txt"), any(), eq(agentId), eq(kbId), eq("structure"), any()))
                .thenReturn(new com.conduit.backendgateway.rag.GraphIngestResult(6, 20, 9, 0, "gpt-4o-mini", 900, 300));

        service.process(kbId, "a.txt", new byte[] {1}, config(com.conduit.backendgateway.domain.rag.KbType.graph,
                "structure", java.util.Map.of("chunk_size", 900, "min_size", 200)));

        verify(aiServiceClient).graphIngest("a.txt", new byte[] {1}, agentId, kbId, "structure",
                java.util.Map.of("size", 900, "min_size", 200));
        verify(repository, never()).insertChunk(any(), anyString(), anyInt(), anyString(), any(), any(), any(), any());
        verify(aiServiceClient, never()).chunkAndEmbed(anyString(), any());
        assertThat(kb.getStatus()).isEqualTo(KbStatus.ready);
    }

    private void stubHybridOk(UUID agentId) {
        kb.setAgentId(agentId);
        when(aiServiceClient.chunkAndEmbed(eq("a.txt"), any(), eq("fixed"), any(), anyBoolean())).thenReturn(
                new ChunkEmbeddingResult("m", 7, List.of(new ChunkEmbeddingResult.Chunk(0, "doan", vector(0.1)))));
        when(aiServiceClient.graphIngest(eq("a.txt"), any(), eq(agentId), eq(kbId), eq("fixed"), any()))
                .thenReturn(new com.conduit.backendgateway.rag.GraphIngestResult(1, 4, 3, 0, "gpt-4o-mini", 90, 60));
    }

    @Test
    void hybridConfigWritesBothPgvectorChunksAndTheGraphThenBecomesReady() {
        UUID agentId = UUID.randomUUID();
        stubHybridOk(agentId);

        service.process(kbId, "a.txt", new byte[] {1}, config(com.conduit.backendgateway.domain.rag.KbType.hybrid,
                "fixed", java.util.Map.of()));

        verify(aiServiceClient).graphIngest(eq("a.txt"), any(), eq(agentId), eq(kbId), eq("fixed"), any());
        verify(repository).insertChunk(eq(kbId), eq("doan"), eq(0), anyString(), any(), any(), any(), any());
        verify(aiServiceClient, never()).graphDelete(any(), any());
        assertThat(kb.getStatus()).isEqualTo(KbStatus.ready);
    }

    @Test
    void hybridGraphFailureFailsTheWholeFileAndWritesNoPgvectorChunks() {
        UUID agentId = UUID.randomUUID();
        stubHybridOk(agentId);
        when(aiServiceClient.graphIngest(anyString(), any(), any(), any(), anyString(), any()))
                .thenThrow(new IllegalStateException("502"));

        service.process(kbId, "a.txt", new byte[] {1}, config(com.conduit.backendgateway.domain.rag.KbType.hybrid,
                "fixed", java.util.Map.of()));

        verify(repository, never()).insertChunk(any(), anyString(), anyInt(), anyString(), any(), any(), any(), any());
        verify(aiServiceClient, never()).graphDelete(any(), any()); // ai-service da tu don khi nap loi
        assertThat(kb.getStatus()).isEqualTo(KbStatus.failed);
    }

    @Test
    void hybridEmbeddingFailureNeverTouchesTheGraph() {
        kb.setAgentId(UUID.randomUUID());
        when(aiServiceClient.chunkAndEmbed(anyString(), any(), anyString(), any(), anyBoolean()))
                .thenThrow(new IllegalStateException("embedding down"));

        service.process(kbId, "a.txt", new byte[] {1}, config(com.conduit.backendgateway.domain.rag.KbType.hybrid,
                "fixed", java.util.Map.of()));

        verify(aiServiceClient, never()).graphIngest(anyString(), any(), any(), any(), anyString(), any());
        assertThat(kb.getStatus()).isEqualTo(KbStatus.failed);
    }

    @Test
    void hybridPgvectorWriteFailureAfterTheGraphWasWrittenRemovesTheGraph() {
        UUID agentId = UUID.randomUUID();
        stubHybridOk(agentId);
        when(repository.insertChunk(any(), anyString(), anyInt(), anyString(), any(), any(), any(), any()))
                .thenThrow(new IllegalStateException("db down"));

        service.process(kbId, "a.txt", new byte[] {1}, config(com.conduit.backendgateway.domain.rag.KbType.hybrid,
                "fixed", java.util.Map.of()));

        verify(aiServiceClient).graphDelete(agentId, kbId);
        assertThat(kb.getStatus()).isEqualTo(KbStatus.failed);
    }

    @Test
    void graphIngestFailureOrEmptyResultMarksTheFileFailed() {
        kb.setAgentId(UUID.randomUUID());
        when(aiServiceClient.graphIngest(anyString(), any(), any(), any(), anyString(), any()))
                .thenThrow(new IllegalStateException("502"));
        service.process(kbId, "a.txt", new byte[] {1}, config(com.conduit.backendgateway.domain.rag.KbType.graph,
                "fixed", java.util.Map.of()));
        assertThat(kb.getStatus()).isEqualTo(KbStatus.failed);

        kb.setStatus(KbStatus.processing);
        // doReturn: stub lai ma khong goi mock dang ne loi (when(...) se ne IllegalStateException cu).
        org.mockito.Mockito.doReturn(new com.conduit.backendgateway.rag.GraphIngestResult(0, 0, 0, 0, "m", 0, 0))
                .when(aiServiceClient).graphIngest(anyString(), any(), any(), any(), anyString(), any());
        service.process(kbId, "a.txt", new byte[] {1}, config(com.conduit.backendgateway.domain.rag.KbType.graph,
                "fixed", java.util.Map.of()));
        assertThat(kb.getStatus()).isEqualTo(KbStatus.failed);
    }

    // K4: chunking_used.method = chunker THAT ai-service bao ve (auto -> structure), kho/tham so luc tai len giu nguyen.
    @Test
    void autoMethodRecordsTheChunkerTheAiServiceChose() {
        var cfg = config(com.conduit.backendgateway.domain.rag.KbType.vector, "auto",
                java.util.Map.of("chunk_size", 1000, "overlap", 0));
        kb.setChunkingUsed(com.conduit.backendgateway.domain.rag.ChunkingUsed.atUpload(cfg));
        when(aiServiceClient.chunkAndEmbed(eq("a.txt"), any(), eq("auto"), any(), anyBoolean())).thenReturn(new ChunkEmbeddingResult(
                "m", 1, List.of(new ChunkEmbeddingResult.Chunk(0, "doan", vector(0.1))), "structure"));

        service.process(kbId, "a.txt", new byte[] {1}, cfg);

        verify(aiServiceClient).chunkAndEmbed("a.txt", new byte[] {1}, "auto", java.util.Map.of("size", 1000, "overlap", 0), false);
        assertThat(kb.getStatus()).isEqualTo(KbStatus.ready);
        assertThat(kb.getChunkingUsed()).isEqualTo(new com.conduit.backendgateway.domain.rag.ChunkingUsed(
                com.conduit.backendgateway.domain.rag.KbType.vector, "auto", "structure",
                java.util.Map.of("chunk_size", 1000, "overlap", 0)));
    }

    @Test
    void graphAutoRecordsTheChunkerFromTheGraphIngestResult() {
        kb.setAgentId(UUID.randomUUID());
        var cfg = config(com.conduit.backendgateway.domain.rag.KbType.graph, "auto", java.util.Map.of());
        kb.setChunkingUsed(com.conduit.backendgateway.domain.rag.ChunkingUsed.atUpload(cfg));
        when(aiServiceClient.graphIngest(anyString(), any(), any(), any(), eq("auto"), any())).thenReturn(
                new com.conduit.backendgateway.rag.GraphIngestResult(2, 1, 0, 0, "m", 1, 1, "fixed"));

        service.process(kbId, "a.txt", new byte[] {1}, cfg);

        assertThat(kb.getChunkingUsed().method()).isEqualTo("fixed");
        assertThat(kb.getChunkingUsed().kbType()).isEqualTo(com.conduit.backendgateway.domain.rag.KbType.graph);
    }

    @Test
    void failedFileKeepsNoChunkerButKeepsTheStoreItWasMeantFor() {
        var cfg = config(com.conduit.backendgateway.domain.rag.KbType.hybrid, "auto", java.util.Map.of());
        kb.setAgentId(UUID.randomUUID());
        kb.setChunkingUsed(com.conduit.backendgateway.domain.rag.ChunkingUsed.atUpload(cfg));
        when(aiServiceClient.chunkAndEmbed(anyString(), any(), anyString(), any(), anyBoolean())).thenThrow(new IllegalStateException("x"));

        service.process(kbId, "a.txt", new byte[] {1}, cfg);

        assertThat(kb.getStatus()).isEqualTo(KbStatus.failed);
        assertThat(kb.getChunkingUsed().method()).isNull();
        assertThat(kb.getChunkingUsed().hasGraph()).isTrue(); // xoa file failed van don phan do thi (neu con)
    }

    @Test
    void methodUsedFallsBackToTheSentMethodExceptAuto() {
        var fixed = new com.conduit.backendgateway.domain.rag.RagConfig.Chunking("fixed", java.util.Map.of());
        var auto = new com.conduit.backendgateway.domain.rag.RagConfig.Chunking("auto", java.util.Map.of());
        assertThat(KnowledgeBaseIngestionService.methodUsed("structure", auto)).isEqualTo("structure");
        assertThat(KnowledgeBaseIngestionService.methodUsed(null, fixed)).isEqualTo("fixed");
        assertThat(KnowledgeBaseIngestionService.methodUsed(null, auto)).isNull();
        assertThat(KnowledgeBaseIngestionService.methodUsed(null, null)).isNull();
    }

    private static String literal(double value) {
        return KnowledgeBaseIngestionService.toVectorLiteral(vector(value));
    }
}
