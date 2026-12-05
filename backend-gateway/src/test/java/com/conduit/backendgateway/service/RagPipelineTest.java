package com.conduit.backendgateway.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import com.conduit.backendgateway.domain.rag.KbType;
import com.conduit.backendgateway.domain.rag.RagConfig;
import com.conduit.backendgateway.rag.AiServiceClient;
import com.conduit.backendgateway.rag.ChunkingParams;
import com.conduit.backendgateway.rag.QueryRewrite;
import com.conduit.backendgateway.repository.KnowledgeBaseRepository.RetrievedChunk;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.junit.jupiter.api.Test;

/**
 * TASK-80: moi buoc cua pipeline RAG tuyen tinh bat/tat lam doi hanh vi that (khong chi luu cau
 * hinh). Khong goi API: truy hoi va ai-service deu la mock.
 */
class RagPipelineTest {

    private static final UUID AGENT = UUID.randomUUID();

    private final KnowledgeRetrievalService vector = mock(KnowledgeRetrievalService.class);
    private final GraphRetrievalService graph = mock(GraphRetrievalService.class);
    private final AiServiceClient ai = mock(AiServiceClient.class);
    private final RagPipeline pipeline = new RagPipeline(vector, graph, ai);

    // Cai dat thuong (khong Mockito) de goi trong luc dang stub khac khong gay UnfinishedStubbing.
    private static RetrievedChunk chunk(String text, String file, int index) {
        return new RetrievedChunk() {
            @Override
            public String getChunkText() {
                return text;
            }

            @Override
            public String getSourceFile() {
                return file;
            }

            @Override
            public Integer getChunkIndex() {
                return index;
            }

            @Override
            public Double getDistance() {
                return 0.1;
            }
        };
    }

    private static RagConfig config(KbType kb, int topK, boolean analyze, boolean retrieve, boolean build,
            boolean callLlm) {
        return new RagConfig(kb, new RagConfig.Chunking("fixed", Map.of()), topK, List.of(
                new RagConfig.PipelineStep("analyze_query", analyze),
                new RagConfig.PipelineStep("retrieve", retrieve),
                new RagConfig.PipelineStep("build_context", build),
                new RagConfig.PipelineStep("call_llm", callLlm)));
    }

    @Test
    void agentWithoutConfigKeepsTheOldVectorBehaviour() {
        when(vector.referenceContextFor(AGENT, "hoc phi?")).thenReturn("CTX");

        RagPipeline.Result result = pipeline.run(AGENT, null, "hoc phi?");

        assertThat(result.referenceContext()).isEqualTo("CTX");
        assertThat(result.callLlm()).isTrue();
        verify(ai, never()).analyzeQuery(anyString());
    }

    @Test
    void defaultPipelineRetrievesWithAgentTopKAndBuildsContext() {
        when(vector.retrieve(AGENT, "hoc phi?", 7)).thenReturn(List.of(chunk("Hoc phi 10 trieu", "a.txt", 0)));

        RagPipeline.Result result = pipeline.run(AGENT, config(KbType.vector, 7, false, true, true, true), "hoc phi?");

        assertThat(result.callLlm()).isTrue();
        assertThat(result.referenceContext()).contains("Hoc phi 10 trieu").contains("<reference_context>");
        verify(ai, never()).analyzeQuery(anyString());
        verify(graph, never()).retrieve(any(), anyString(), any());
    }

    @Test
    void hardenedContextFlagSwitchesTheFrameForTheRetrievedChunks() {
        // TASK-77b: co "hardened-context" thi ngu canh datamark + cau nhac lai; tat thi khung goc (mac dinh).
        when(vector.retrieve(AGENT, "hoc phi?", 5)).thenReturn(List.of(chunk("Hoc phi 10 trieu", "a.txt", 0)));
        RagConfig cfg = config(KbType.vector, 5, false, true, true, true);

        String original = pipeline.run(AGENT, cfg, "hoc phi?").referenceContext();
        pipeline.setHardenedContext(true);
        String hardened = pipeline.run(AGENT, cfg, "hoc phi?").referenceContext();

        assertThat(original).contains("Hoc phi 10 trieu").doesNotContain("ˆ");
        assertThat(hardened).contains("Hocˆphiˆ10ˆtrieu").endsWith("tin nhắn kế tiếp.");
    }

    @Test
    void analyzeQueryRewritesTheQuestionUsedForRetrieval() {
        when(ai.analyzeQuery("cho minh hoi hoc phi bao nhieu a"))
                .thenReturn(new QueryRewrite("hoc phi", "gpt-4o-mini", 40, 5));
        when(vector.retrieve(AGENT, "hoc phi", 5)).thenReturn(List.of(chunk("x", "a.txt", 1)));

        RagPipeline.Result result = pipeline.run(AGENT, config(KbType.vector, 5, true, true, true, true),
                "cho minh hoi hoc phi bao nhieu a");

        verify(vector).retrieve(AGENT, "hoc phi", 5);
        verify(vector, never()).retrieve(eq(AGENT), eq("cho minh hoi hoc phi bao nhieu a"), any());
        assertThat(result.referenceContext()).isNotNull();
    }

    @Test
    void analyzeQueryFailureFallsBackToTheOriginalQuestion() {
        when(ai.analyzeQuery(anyString())).thenThrow(new IllegalStateException("ai-service down"));
        when(vector.retrieve(AGENT, "cau goc", 5)).thenReturn(List.of());

        RagPipeline.Result result = pipeline.run(AGENT, config(KbType.vector, 5, true, true, true, true), "cau goc");

        verify(vector).retrieve(AGENT, "cau goc", 5);
        assertThat(result.referenceContext()).isNull();
        assertThat(result.callLlm()).isTrue();
    }

    @Test
    void disablingRetrieveSkipsTheSearchEntirely() {
        RagPipeline.Result result = pipeline.run(AGENT, config(KbType.vector, 5, false, false, false, true), "x");

        verify(vector, never()).retrieve(any(), anyString(), any());
        verify(graph, never()).retrieve(any(), anyString(), any());
        assertThat(result.referenceContext()).isNull();
        assertThat(result.callLlm()).isTrue();
    }

    @Test
    void disablingBuildContextRetrievesButAddsNoContextToThePrompt() {
        when(vector.retrieve(AGENT, "x", 5)).thenReturn(List.of(chunk("t", "a.txt", 0)));

        RagPipeline.Result result = pipeline.run(AGENT, config(KbType.vector, 5, false, true, false, true), "x");

        assertThat(result.referenceContext()).isNull();
        assertThat(result.chunks()).hasSize(1);
        assertThat(result.callLlm()).isTrue();
    }

    @Test
    void disablingCallLlmIsReportedSoTheChatDoesNotCallTheProvider() {
        when(vector.retrieve(AGENT, "x", 5)).thenReturn(List.of(chunk("t", "a.txt", 3)));

        RagPipeline.Result result = pipeline.run(AGENT, config(KbType.vector, 5, false, true, true, false), "x");

        assertThat(result.callLlm()).isFalse();
        assertThat(result.chunks()).extracting(RetrievedChunk::getChunkIndex).containsExactly(3);
    }

    @Test
    void graphKbTypeRetrievesFromTheGraphNotThePgvectorTable() {
        when(graph.retrieve(AGENT, "x", 4)).thenReturn(List.of(chunk("quan he", "g.txt", 2)));

        RagPipeline.Result result = pipeline.run(AGENT, config(KbType.graph, 4, false, true, true, true), "x");

        verify(graph).retrieve(AGENT, "x", 4);
        verify(vector, never()).retrieve(any(), anyString(), any());
        assertThat(result.referenceContext()).contains("quan he");
    }

    @Test
    void hybridRetrievesDepthTwentyFromBothStoresAndFusesThemWithRrf() {
        when(vector.retrieve(AGENT, "x", 20)).thenReturn(List.of(chunk("v1", "a.txt", 0), chunk("v2", "a.txt", 1)));
        when(graph.retrieve(AGENT, "x", 20)).thenReturn(List.of(chunk("g1", "a.txt", 1), chunk("g2", "b.txt", 0)));

        RagPipeline.Result result = pipeline.run(AGENT, config(KbType.hybrid, 3, false, true, true, true), "x");

        verify(vector).retrieve(AGENT, "x", 20);
        verify(graph).retrieve(AGENT, "x", 20);
        // a#1: hang 2 vector + hang 1 graph; a#0: hang 1 vector; b#0: hang 2 graph -> cat o top_k = 3
        assertThat(result.chunks()).extracting(c -> c.getSourceFile() + "#" + c.getChunkIndex())
                .containsExactly("a.txt#1", "a.txt#0", "b.txt#0");
    }

    @Test
    void hybridFallsBackToTheVectorSideWhenTheGraphReturnsNothing() {
        when(vector.retrieve(AGENT, "x", 20)).thenReturn(List.of(chunk("v1", "a.txt", 0), chunk("v2", "a.txt", 1)));
        when(graph.retrieve(AGENT, "x", 20)).thenReturn(List.of());

        RagPipeline.Result result = pipeline.run(AGENT, config(KbType.hybrid, 5, false, true, true, true), "x");

        assertThat(result.chunks()).extracting(RetrievedChunk::getChunkIndex).containsExactly(0, 1);
    }

    @Test
    void retrieveOnlyFollowsTheHybridTypeAndTheTopKOverride() {
        when(vector.retrieve(AGENT, "x", 20)).thenReturn(List.of(chunk("v1", "a.txt", 0), chunk("v2", "a.txt", 1)));
        when(graph.retrieve(AGENT, "x", 20)).thenReturn(List.of(chunk("g1", "b.txt", 0)));

        List<RetrievedChunk> hits = pipeline.retrieveOnly(AGENT, config(KbType.hybrid, 5, false, true, true, true), "x", 2);

        assertThat(hits).hasSize(2);
    }

    @Test
    void chunkingParamsAreRenamedForAiService() {
        Map<String, Object> cfg = Map.of("chunk_size", 800, "overlap", 100, "min_size", 200);
        assertThat(ChunkingParams.forAiService("recursive", cfg))
                .containsOnly(Map.entry("size", 800), Map.entry("overlap", 100), Map.entry("min_size", 200));
        assertThat(ChunkingParams.forAiService("semantic", Map.of("chunk_size", 800, "buffer", 1)))
                .containsOnly(Map.entry("max_size", 800), Map.entry("buffer", 1));
        assertThat(ChunkingParams.forAiService("fixed", null)).isEmpty();
    }
}
