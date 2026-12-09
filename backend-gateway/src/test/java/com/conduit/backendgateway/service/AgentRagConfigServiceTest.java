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
    void owner_canPutConfig_onPublishedAgent_andPipelineIsFilledInFixedOrder() {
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
                .containsExactly("analyze_query", "retrieve", "build_context", "call_llm");
        assertThat(cfg.pipeline()).extracting(RagConfig.PipelineStep::enabled)
                .containsExactly(true, true, true, true);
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
                .extracting(RagConfig.PipelineStep::enabled).containsExactly(false, true, false, false);
    }
}
