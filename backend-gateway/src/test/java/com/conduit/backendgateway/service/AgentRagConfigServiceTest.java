package com.conduit.backendgateway.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import com.conduit.backendgateway.domain.Agent;
import com.conduit.backendgateway.domain.enums.AgentStatus;
import com.conduit.backendgateway.domain.enums.UserRole;
import com.conduit.backendgateway.domain.enums.UserStatus;
import com.conduit.backendgateway.domain.rag.KbType;
import com.conduit.backendgateway.domain.rag.RagConfig;
import com.conduit.backendgateway.dto.agent.RagConfigRequest;
import com.conduit.backendgateway.dto.agent.RagConfigResponse;
import com.conduit.backendgateway.exception.ForbiddenActionException;
import com.conduit.backendgateway.exception.InvalidRagConfigException;
import com.conduit.backendgateway.exception.ResourceNotFoundException;
import com.conduit.backendgateway.repository.AgentRepository;
import com.conduit.backendgateway.security.UserPrincipal;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

/** TASK-79: ABAC + chuan hoa cau hinh RAG. AgentRepository la mock. */
@ExtendWith(MockitoExtension.class)
class AgentRagConfigServiceTest {

    @Mock private AgentRepository agentRepository;

    private AgentRagConfigService service;
    private UUID ownerId;
    private Agent agent;

    @BeforeEach
    void setUp() {
        service = new AgentRagConfigService(agentRepository, "hnsw");
        ownerId = UUID.randomUUID();
        agent = new Agent();
        agent.setId(UUID.randomUUID());
        agent.setCreatorId(ownerId);
        agent.setTitle("Tutor");
        // Agent da publish van doi cau hinh RAG duoc (khac PATCH /agents/{id}).
        agent.setStatus(AgentStatus.published);
    }

    private void stubFind() {
        when(agentRepository.findById(agent.getId())).thenReturn(Optional.of(agent));
    }

    private void stubSave() {
        when(agentRepository.saveAndFlush(any(Agent.class))).thenAnswer(inv -> inv.getArgument(0));
    }

    private static UserPrincipal principal(UUID id, UserRole role) {
        return new UserPrincipal(id, "x@conduit.dev", role, UserStatus.active);
    }

    private static RagConfigRequest request(String kbType, String method, Integer topK,
            List<RagConfigRequest.PipelineStep> pipeline) {
        // semantic khong co overlap (ai-service chunking.METHOD_PARAMS).
        Map<String, Object> params = method.equals("semantic")
                ? Map.of("chunk_size", 800) : Map.of("chunk_size", 800, "overlap", 100);
        return new RagConfigRequest(kbType, new RagConfigRequest.Chunking(method, params), topK, pipeline);
    }

    @Test
    void owner_canPutConfig_onPublishedAgent_andMissingModulesAreFilledInCanonicalOrder() {
        stubFind();
        stubSave();

        RagConfigResponse res = service.put(agent.getId(), principal(ownerId, UserRole.creator),
                request("vector", "recursive", null,
                        List.of(new RagConfigRequest.PipelineStep("analyze_query", true))));

        RagConfig cfg = res.ragConfig();
        assertThat(cfg.kbType()).isEqualTo(KbType.vector);
        assertThat(cfg.chunking().method()).isEqualTo("recursive");
        assertThat(cfg.topK()).isEqualTo(5);
        assertThat(cfg.pipeline()).extracting(RagConfig.PipelineStep::step)
                .containsExactly("detect_language", "rewrite_query", "recall_memory", "retrieve",
                        "filter_relevance", "build_context", "web_search", "call_llm"); // analyze_query -> rewrite_query
        assertThat(cfg.pipeline()).extracting(RagConfig.PipelineStep::enabled)
                .containsExactly(false, true, false, true, true, true, true, true); // filter_relevance, web_search bat mac dinh
        assertThat(res.indexMethod()).isEqualTo("hnsw");
        assertThat(agent.getRagConfig()).isEqualTo(cfg);
    }

    @Test
    void admin_canPutConfig_onSomeoneElsesAgent() {
        stubFind();
        stubSave();

        RagConfigResponse res = service.put(agent.getId(), principal(UUID.randomUUID(), UserRole.admin),
                request("graph", "semantic", 3, null));

        assertThat(res.ragConfig().kbType()).isEqualTo(KbType.graph);
        assertThat(res.ragConfig().pipeline().get(0).enabled()).isFalse(); // analyze_query mac dinh tat
    }

    @Test
    void hybridKbTypeIsAccepted() {
        stubFind();
        stubSave();

        RagConfigResponse res = service.put(agent.getId(), principal(ownerId, UserRole.creator),
                request("hybrid", "fixed", 5, null));

        assertThat(res.ragConfig().kbType()).isEqualTo(KbType.hybrid);
    }

    @Test
    void otherCreator_isForbidden_forGetPutAndDelete() {
        stubFind();
        UserPrincipal other = principal(UUID.randomUUID(), UserRole.creator);

        assertThatThrownBy(() -> service.get(agent.getId(), other)).isInstanceOf(ForbiddenActionException.class);
        assertThatThrownBy(() -> service.put(agent.getId(), other, request("vector", "fixed", 5, null)))
                .isInstanceOf(ForbiddenActionException.class);
        assertThatThrownBy(() -> service.delete(agent.getId(), other)).isInstanceOf(ForbiddenActionException.class);
        verify(agentRepository, never()).saveAndFlush(any());
    }

    @Test
    void buyerWithUserRole_isForbidden() {
        stubFind();
        assertThatThrownBy(() -> service.get(agent.getId(), principal(UUID.randomUUID(), UserRole.user)))
                .isInstanceOf(ForbiddenActionException.class);
    }

    @Test
    void missingAgent_is404() {
        UUID missing = UUID.randomUUID();
        when(agentRepository.findById(missing)).thenReturn(Optional.empty());
        assertThatThrownBy(() -> service.get(missing, principal(ownerId, UserRole.creator)))
                .isInstanceOf(ResourceNotFoundException.class);
    }

    @Test
    void delete_clearsConfig() {
        agent.setRagConfig(AgentRagConfigService.normalize(request("vector", "fixed", 5, null)));
        stubFind();
        stubSave();

        service.delete(agent.getId(), principal(ownerId, UserRole.creator));

        assertThat(agent.getRagConfig()).isNull();
    }

    @Test
    void invalidValues_areRejected() {
        assertThatThrownBy(() -> AgentRagConfigService.normalize(request("sql", "fixed", 5, null)))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("kb_type");
        assertThatThrownBy(() -> AgentRagConfigService.normalize(request("vector", "magic", 5, null)))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("chunking.method");
        assertThatThrownBy(() -> AgentRagConfigService.normalize(request("vector", "fixed", 0, null)))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("top_k");
        assertThatThrownBy(() -> AgentRagConfigService.normalize(request("vector", "fixed", 5,
                List.of(new RagConfigRequest.PipelineStep("drop_tables", true)))))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("pipeline step");
        assertThatThrownBy(() -> AgentRagConfigService.normalize(request("vector", "fixed", 5,
                List.of(new RagConfigRequest.PipelineStep("retrieve", true),
                        new RagConfigRequest.PipelineStep("retrieve", false)))))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("duplicated");
    }

    @Test
    void overlapMustBeSmallerThanChunkSize() {
        RagConfigRequest bad = new RagConfigRequest("vector",
                new RagConfigRequest.Chunking("fixed", Map.of("chunk_size", 500, "overlap", 500)), 5, null);
        assertThatThrownBy(() -> AgentRagConfigService.normalize(bad))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("overlap");

        RagConfigRequest notInt = new RagConfigRequest("vector",
                new RagConfigRequest.Chunking("fixed", Map.of("chunk_size", "big")), 5, null);
        assertThatThrownBy(() -> AgentRagConfigService.normalize(notInt))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("integer");
    }

    @Test
    void overlapMustBeBelowHalfOfChunkSize_likeAiService() {
        RagConfigRequest half = new RagConfigRequest("vector",
                new RagConfigRequest.Chunking("fixed", Map.of("chunk_size", 500, "overlap", 250)), 5, null);
        assertThatThrownBy(() -> AgentRagConfigService.normalize(half))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("half");

        RagConfigRequest ok = new RagConfigRequest("vector",
                new RagConfigRequest.Chunking("fixed", Map.of("chunk_size", 500, "overlap", 249)), 5, null);
        assertThat(AgentRagConfigService.normalize(ok).chunking().params()).containsEntry("overlap", 249);
    }

    @Test
    void paramsNotSupportedByTheMethodAreRejected() {
        RagConfigRequest semanticOverlap = new RagConfigRequest("vector",
                new RagConfigRequest.Chunking("semantic", Map.of("overlap", 100)), 5, null);
        assertThatThrownBy(() -> AgentRagConfigService.normalize(semanticOverlap))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("not supported");

        RagConfigRequest unknown = new RagConfigRequest("vector",
                new RagConfigRequest.Chunking("fixed", Map.of("foo", 1)), 5, null);
        assertThatThrownBy(() -> AgentRagConfigService.normalize(unknown))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("foo");
    }

    // K4: auto nhan tham so chung cua structure va fixed, tu choi tham so rieng cua mot phuong phap.
    @Test
    void autoAcceptsOnlyParamsSharedByStructureAndFixed() {
        RagConfigRequest auto = new RagConfigRequest("hybrid",
                new RagConfigRequest.Chunking("auto", Map.of("chunk_size", 1000, "overlap", 0)), 5, null);
        assertThat(AgentRagConfigService.normalize(auto).chunking().method()).isEqualTo("auto");

        for (Map<String, Object> bad : List.<Map<String, Object>>of(
                Map.of("min_size", 200), Map.of("breakpoint_percentile", 90), Map.of("buffer", 1))) {
            RagConfigRequest request = new RagConfigRequest("vector", new RagConfigRequest.Chunking("auto", bad), 5, null);
            assertThatThrownBy(() -> AgentRagConfigService.normalize(request))
                    .as(bad.toString())
                    .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("not supported");
        }
        assertThat(com.conduit.backendgateway.rag.ChunkingParams.forAiService("auto", Map.of("chunk_size", 700, "overlap", 0)))
                .isEqualTo(Map.of("size", 700, "overlap", 0));
    }

    @Test
    void nativeParamsOfStructureAndSemanticAreAccepted() {
        RagConfigRequest structure = new RagConfigRequest("vector",
                new RagConfigRequest.Chunking("structure", Map.of("chunk_size", 800, "min_size", 200)), 5, null);
        assertThat(AgentRagConfigService.normalize(structure).chunking().params()).containsEntry("min_size", 200);

        RagConfigRequest semantic = new RagConfigRequest("vector",
                new RagConfigRequest.Chunking("semantic", Map.of("breakpoint_percentile", 90, "buffer", 1)), 5, null);
        assertThat(AgentRagConfigService.normalize(semantic).chunking().params())
                .containsEntry("breakpoint_percentile", 90);
    }

    @Test
    void buildContextNeedsRetrieve() {
        RagConfigRequest bad = request("vector", "fixed", 5,
                List.of(new RagConfigRequest.PipelineStep("retrieve", false)));
        assertThatThrownBy(() -> AgentRagConfigService.normalize(bad))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("build_context");

        RagConfigRequest retrievalOnly = request("vector", "fixed", 5, List.of(
                new RagConfigRequest.PipelineStep("build_context", false),
                new RagConfigRequest.PipelineStep("call_llm", false)));
        assertThat(AgentRagConfigService.normalize(retrievalOnly).pipeline())
                .extracting(RagConfig.PipelineStep::enabled)
                .containsExactly(false, false, false, true, true, false, true, false);
    }

    private static RagConfigRequest.PipelineStep step(String name, boolean on) {
        return new RagConfigRequest.PipelineStep(name, on);
    }

    private static RagConfigRequest.PipelineStep step(String name, boolean on, Map<String, Object> params) {
        return new RagConfigRequest.PipelineStep(name, on, params);
    }

    // ---- K2a: retrieve.bm25 ------------------------------------------------------------------------------------------

    private static RagConfigRequest withBm25(String kbType, Object bm25) {
        return new RagConfigRequest(kbType, new RagConfigRequest.Chunking("structure", Map.of("chunk_size", 500)), 5,
                List.of(step("retrieve", true, Map.of("context_chars", 5000, "bm25", bm25)), step("build_context", true),
                        step("call_llm", true)));
    }

    @Test
    void bm25IsAcceptedOnAVectorKnowledgeBaseAndKeptInTheRetrieveStep() {
        RagConfig cfg = AgentRagConfigService.normalize(withBm25("vector", true));

        assertThat(cfg.pipeline().stream().filter(s -> s.step().equals("retrieve")).findFirst().orElseThrow().params())
                .containsEntry("bm25", true).containsEntry("context_chars", 5000);
    }

    @Test
    void bm25IsRejectedOnGraphAndVectorGraphHybridKnowledgeBases() {
        for (String kb : List.of("graph", "hybrid")) {
            assertThatThrownBy(() -> AgentRagConfigService.normalize(withBm25(kb, true)))
                    .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("bm25 requires kb_type vector");
        }
        // Tat bm25 thi kho nao cung duoc.
        assertThat(AgentRagConfigService.normalize(withBm25("graph", false)).kbType()).isEqualTo(KbType.graph);
    }

    @Test
    void bm25MustBeABoolean() {
        assertThatThrownBy(() -> AgentRagConfigService.normalize(withBm25("vector", "yes")))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("bm25");
    }

    // ---- K2b: metadata ----------------------------------------------------------------------------------------------

    private static RagConfigRequest withMetadata(String kbType, String method, Object prefix, Map<String, Object> retrieve) {
        return new RagConfigRequest(kbType, new RagConfigRequest.Chunking(method, Map.of("metadata_prefix", prefix)), 5,
                List.of(step("retrieve", true, retrieve), step("build_context", true), step("call_llm", true)));
    }

    @Test
    void metadataPrefixIsAcceptedForEveryChunkingMethodAndKeptInParams() {
        for (String method : List.of("auto", "fixed", "recursive", "structure", "semantic")) {
            RagConfig cfg = AgentRagConfigService.normalize(withMetadata("vector", method, true, Map.of()));
            assertThat(cfg.chunking().params()).containsEntry("metadata_prefix", true);
        }
        assertThat(AgentRagConfigService.normalize(withMetadata("hybrid", "structure", true, Map.of())).kbType())
                .isEqualTo(KbType.hybrid);
    }

    @Test
    void metadataPrefixMustBeABooleanAndIsRejectedOnGraph() {
        assertThatThrownBy(() -> AgentRagConfigService.normalize(withMetadata("vector", "structure", "yes", Map.of())))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("metadata_prefix must be a boolean");
        assertThatThrownBy(() -> AgentRagConfigService.normalize(withMetadata("graph", "structure", true, Map.of())))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("metadata_prefix requires");
        assertThat(AgentRagConfigService.normalize(withMetadata("graph", "structure", false, Map.of())).kbType())
                .isEqualTo(KbType.graph);
    }

    @Test
    void bm25MetadataNeedsBm25() {
        assertThatThrownBy(() -> AgentRagConfigService.normalize(withMetadata("vector", "structure", false,
                Map.of("bm25_metadata", true))))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("bm25_metadata requires bm25");
        RagConfig ok = AgentRagConfigService.normalize(withMetadata("vector", "structure", false,
                Map.of("bm25", true, "bm25_metadata", true)));
        assertThat(ok.pipeline().stream().filter(s -> s.step().equals("retrieve")).findFirst().orElseThrow().params())
                .containsEntry("bm25_metadata", true);
    }

    @Test
    void webSearchNeedsFilterRelevanceAndComesAfterIt() {
        assertThatThrownBy(() -> AgentRagConfigService.normalizePipeline(List.of(
                step("filter_relevance", false), step("web_search", true))))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("web_search needs filter_relevance");
        assertThatThrownBy(() -> AgentRagConfigService.normalizePipeline(List.of(
                step("retrieve", true), step("web_search", true), step("filter_relevance", true),
                step("call_llm", true))))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("filter_relevance must come before");
        // Tat filter_relevance thi web_search thieu duoc chen o trang thai tat (khong loi).
        assertThat(AgentRagConfigService.normalizePipeline(List.of(step("filter_relevance", false))))
                .filteredOn(x -> x.step().equals("web_search")).extracting(RagConfig.PipelineStep::enabled)
                .containsExactly(false);
    }

    @Test
    void creatorOrderIsKeptAndOldFourStepConfigStaysValid() {
        // Cau hinh 4 buoc cu (analyze_query, retrieve, build_context, call_llm) van hop le.
        List<RagConfig.PipelineStep> old = AgentRagConfigService.normalizePipeline(List.of(
                step("analyze_query", false), step("retrieve", true), step("build_context", true),
                step("call_llm", true)));
        assertThat(old).extracting(RagConfig.PipelineStep::step).containsExactly(
                "detect_language", "rewrite_query", "recall_memory", "retrieve", "filter_relevance",
                "build_context", "web_search", "call_llm");

        // Doi cho: detect_language sau rewrite_query (ca hai truoc retrieve) la hop le va duoc giu nguyen.
        List<RagConfig.PipelineStep> custom = AgentRagConfigService.normalizePipeline(List.of(
                step("rewrite_query", true), step("detect_language", true), step("retrieve", true),
                step("filter_relevance", true, Map.of("max_distance", 0.5)), step("build_context", true),
                step("call_llm", true)));
        assertThat(custom).extracting(RagConfig.PipelineStep::step).containsExactly(
                "rewrite_query", "detect_language", "recall_memory", "retrieve", "filter_relevance",
                "build_context", "web_search", "call_llm");
        assertThat(custom.get(4).params()).containsEntry("max_distance", 0.5);
    }

    @Test
    void orderRulesAreEnforcedOnEnabledStepsOnly() {
        // retrieve truoc rewrite_query
        assertThatThrownBy(() -> AgentRagConfigService.normalizePipeline(List.of(
                step("retrieve", true), step("rewrite_query", true), step("build_context", true),
                step("call_llm", true))))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("rewrite_query must come before retrieve");
        // ...nhung rewrite_query TAT thi dat dau cung duoc
        AgentRagConfigService.normalizePipeline(List.of(
                step("retrieve", true), step("rewrite_query", false), step("build_context", true),
                step("call_llm", true)));
        // filter_relevance truoc retrieve
        assertThatThrownBy(() -> AgentRagConfigService.normalizePipeline(List.of(
                step("filter_relevance", true), step("retrieve", true), step("build_context", true),
                step("call_llm", true))))
                .isInstanceOf(InvalidRagConfigException.class)
                .hasMessageContaining("retrieve must come before filter_relevance");
        // build_context truoc retrieve
        assertThatThrownBy(() -> AgentRagConfigService.normalizePipeline(List.of(
                step("build_context", true), step("retrieve", true), step("call_llm", true))))
                .isInstanceOf(InvalidRagConfigException.class)
                .hasMessageContaining("retrieve must come before build_context");
        // call_llm khong o cuoi
        assertThatThrownBy(() -> AgentRagConfigService.normalizePipeline(List.of(
                step("call_llm", true), step("retrieve", true))))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("call_llm must be the last");
        // filter_relevance can retrieve
        assertThatThrownBy(() -> AgentRagConfigService.normalizePipeline(List.of(
                step("retrieve", false), step("filter_relevance", true), step("build_context", false),
                step("call_llm", true))))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("filter_relevance needs retrieve");
        // build_context can retrieve hoac recall_memory
        AgentRagConfigService.normalizePipeline(List.of(
                step("recall_memory", true), step("retrieve", false), step("build_context", true),
                step("call_llm", true)));
        // module trung
        assertThatThrownBy(() -> AgentRagConfigService.normalizePipeline(List.of(
                step("retrieve", true), step("analyze_query", false), step("rewrite_query", true),
                step("call_llm", true))))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("duplicated");
        // ten la
        assertThatThrownBy(() -> AgentRagConfigService.normalizePipeline(List.of(step("rerank", true))))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("must be one of");
    }

    @Test
    void stepParamsAreValidatedPerModule() {
        List<RagConfig.PipelineStep> ok = AgentRagConfigService.normalizePipeline(List.of(
                step("rewrite_query", true, Map.of("use_history", true, "history_turns", 4)),
                step("retrieve", true, Map.of("top_k", 8, "context_chars", 5000)),
                step("call_llm", true)));
        assertThat(ok.get(1).params()).containsEntry("history_turns", 4);
        assertThat(ok.get(3).params()).containsEntry("context_chars", 5000);

        assertThatThrownBy(() -> AgentRagConfigService.normalizePipeline(List.of(
                step("rewrite_query", true, Map.of("history_turns", 11)))))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("history_turns");
        assertThatThrownBy(() -> AgentRagConfigService.normalizePipeline(List.of(
                step("retrieve", true, Map.of("top_k", 0)))))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("top_k");
        assertThatThrownBy(() -> AgentRagConfigService.normalizePipeline(List.of(
                step("retrieve", true, Map.of("context_chars", "5000")))))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("context_chars");
        assertThatThrownBy(() -> AgentRagConfigService.normalizePipeline(List.of(
                step("rewrite_query", true, Map.of("use_history", "yes")))))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("use_history");
        assertThatThrownBy(() -> AgentRagConfigService.normalizePipeline(List.of(
                step("build_context", true, Map.of("x", 1)))))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("does not accept param");
        assertThatThrownBy(() -> AgentRagConfigService.normalizePipeline(List.of(
                step("filter_relevance", true, Map.of("max_distance", 3.0)))))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("max_distance");
        assertThatThrownBy(() -> AgentRagConfigService.normalizePipeline(List.of(
                step("filter_relevance", true, Map.of("gate_only", "yes")))))
                .isInstanceOf(InvalidRagConfigException.class).hasMessageContaining("gate_only");
    }

    @Test
    void filterRelevanceIsOnByDefaultRightAfterRetrieveButOffWhenRetrieveIsOff() {
        List<RagConfig.PipelineStep> withRetrieve = AgentRagConfigService.normalizePipeline(List.of(
                step("retrieve", true), step("build_context", true), step("call_llm", true)));
        assertThat(withRetrieve).extracting(RagConfig.PipelineStep::step).containsSubsequence("retrieve", "filter_relevance");
        assertThat(withRetrieve.stream().filter(p -> p.step().equals("filter_relevance")).findFirst().orElseThrow()
                .enabled()).isTrue();

        // Chi dung bo nho (retrieve tat): filter_relevance chen vao nhung tat, khong lam cau hinh hop le bi 400.
        List<RagConfig.PipelineStep> memoryOnly = AgentRagConfigService.normalizePipeline(List.of(
                step("recall_memory", true), step("retrieve", false), step("build_context", true), step("call_llm", true)));
        assertThat(memoryOnly.stream().filter(p -> p.step().equals("filter_relevance")).findFirst().orElseThrow()
                .enabled()).isFalse();
    }
}
