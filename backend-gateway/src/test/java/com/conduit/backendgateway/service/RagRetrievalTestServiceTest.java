package com.conduit.backendgateway.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import com.conduit.backendgateway.domain.Agent;
import com.conduit.backendgateway.domain.enums.UserRole;
import com.conduit.backendgateway.domain.enums.UserStatus;
import com.conduit.backendgateway.domain.rag.KbType;
import com.conduit.backendgateway.domain.rag.RagConfig;
import com.conduit.backendgateway.dto.agent.RetrievalTestRequest;
import com.conduit.backendgateway.dto.agent.RetrievalTestResponse;
import com.conduit.backendgateway.exception.ForbiddenActionException;
import com.conduit.backendgateway.exception.ResourceNotFoundException;
import com.conduit.backendgateway.rag.AiServiceClient;
import com.conduit.backendgateway.repository.AgentRepository;
import com.conduit.backendgateway.repository.KnowledgeBaseRepository.RetrievedChunk;
import com.conduit.backendgateway.security.UserPrincipal;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import org.junit.jupiter.api.Test;

/**
 * Thử truy hồi cho creator: ABAC (chủ agent hoặc admin), đúng kho theo cấu hình, không gọi LLM/analyze_query.
 * Mọi phụ thuộc đều là mock; không gọi API có phí.
 */
class RagRetrievalTestServiceTest {

    private final AgentRepository agentRepository = mock(AgentRepository.class);
    private final KnowledgeRetrievalService vector = mock(KnowledgeRetrievalService.class);
    private final GraphRetrievalService graph = mock(GraphRetrievalService.class);
    private final AiServiceClient ai = mock(AiServiceClient.class);
    private final com.conduit.backendgateway.repository.KnowledgeBaseRepository kbRepository =
            mock(com.conduit.backendgateway.repository.KnowledgeBaseRepository.class);
    private final RagRetrievalTestService service =
            new RagRetrievalTestService(agentRepository, new RagPipeline(vector, graph, ai), kbRepository);

    private final UUID ownerId = UUID.randomUUID();
    private final Agent agent = agentOwnedBy(ownerId);

    private static Agent agentOwnedBy(UUID creatorId) {
        Agent a = new Agent();
        a.setId(UUID.randomUUID());
        a.setCreatorId(creatorId);
        return a;
    }

    private static UserPrincipal principal(UUID id, UserRole role) {
        return new UserPrincipal(id, "u@x.dev", role, UserStatus.active);
    }

    private static RetrievedChunk chunk(String text, String file, int index, double distance) {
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
                return distance;
            }
        };
    }

    private static RagConfig config(KbType kb, int topK) {
        return new RagConfig(kb, new RagConfig.Chunking("fixed", Map.of()), topK, List.of());
    }

    @Test
    void ownerGetsVectorHitsWithAgentTopKWhenNoOverride() {
        agent.setRagConfig(config(KbType.vector, 7));
        when(agentRepository.findById(agent.getId())).thenReturn(Optional.of(agent));
        when(vector.retrieve(agent.getId(), "hoc phi?", 7)).thenReturn(List.of(chunk("Hoc phi 10 trieu", "a.txt", 2, 0.12)));

        RetrievalTestResponse response = service.test(agent.getId(), principal(ownerId, UserRole.creator),
                new RetrievalTestRequest("hoc phi?", null));

        assertThat(response.kbType()).isEqualTo("vector");
        assertThat(response.topK()).isEqualTo(7);
        assertThat(response.hits()).singleElement().satisfies(h -> {
            assertThat(h.sourceFile()).isEqualTo("a.txt");
            assertThat(h.chunkIndex()).isEqualTo(2);
            assertThat(h.distance()).isEqualTo(0.12);
            assertThat(h.text()).isEqualTo("Hoc phi 10 trieu");
        });
        verify(graph, never()).retrieve(any(), anyString(), any());
        verify(ai, never()).analyzeQuery(anyString());
    }

    @Test
    void requestTopKOverridesTheConfigAndGraphAgentsUseTheGraphStore() {
        agent.setRagConfig(config(KbType.graph, 5));
        when(agentRepository.findById(agent.getId())).thenReturn(Optional.of(agent));
        when(graph.retrieve(agent.getId(), "uit", 3)).thenReturn(List.of(chunk("UIT", "b.txt", 0, 0.33)));

        RetrievalTestResponse response = service.test(agent.getId(), principal(ownerId, UserRole.creator),
                new RetrievalTestRequest("uit", 3));

        assertThat(response.kbType()).isEqualTo("graph");
        assertThat(response.topK()).isEqualTo(3);
        assertThat(response.distanceKind()).isEqualTo("graph");
        assertThat(response.hits()).hasSize(1);
        verify(vector, never()).retrieve(any(), anyString(), any());
    }

    @Test
    void hybridAgentsAreFusedFromBothStores() {
        agent.setRagConfig(config(KbType.hybrid, 5));
        when(agentRepository.findById(agent.getId())).thenReturn(Optional.of(agent));
        when(vector.retrieve(agent.getId(), "q", 20)).thenReturn(List.of(chunk("V", "a.txt", 0, 0.1)));
        when(graph.retrieve(agent.getId(), "q", 20)).thenReturn(List.of(chunk("V", "a.txt", 0, 0.3), chunk("G", "b.txt", 1, 0.4)));

        RetrievalTestResponse response = service.test(agent.getId(), principal(ownerId, UserRole.creator),
                new RetrievalTestRequest("q", null));

        assertThat(response.kbType()).isEqualTo("hybrid");
        assertThat(response.distanceKind()).isEqualTo("rrf");
        assertThat(response.hits()).extracting(h -> h.sourceFile()).containsExactly("a.txt", "b.txt");
        assertThat(response.hits().get(0).distance()).isEqualTo(0.0);
    }

    @Test
    void agentWithoutRagConfigIsTreatedAsVectorWithTheSystemDefaultTopK() {
        agent.setRagConfig(null);
        when(agentRepository.findById(agent.getId())).thenReturn(Optional.of(agent));
        when(vector.retrieve(agent.getId(), "x", null)).thenReturn(List.of());

        RetrievalTestResponse response = service.test(agent.getId(), principal(ownerId, UserRole.creator),
                new RetrievalTestRequest("x", null));

        assertThat(response.kbType()).isEqualTo("vector");
        assertThat(response.hits()).isEmpty();
    }

    // ---- K5: thu hang, tieu de, vi tri; ngan sach ky tu -----------------------------------------------------------

    private static com.conduit.backendgateway.repository.KnowledgeBaseRepository.ChunkMetadata meta(
            String file, int index, String text, String prefix, String headingJson, Integer start, Integer end) {
        return new com.conduit.backendgateway.repository.KnowledgeBaseRepository.ChunkMetadata() {
            public String getSourceFile() { return file; }
            public Integer getChunkIndex() { return index; }
            public String getTextHash() { return RagRetrievalTestService.md5(text); }
            public String getContextPrefix() { return prefix; }
            public String getHeadingPath() { return headingJson; }
            public Integer getStartChar() { return start; }
            public Integer getEndChar() { return end; }
        };
    }

    @Test
    void savedContextBudgetIsReportedInsteadOfTopKAndHitsCarryRankHeadingsAndOffsets() {
        agent.setRagConfig(new RagConfig(KbType.vector, new RagConfig.Chunking("structure", Map.of()), 5,
                List.of(new RagConfig.PipelineStep("retrieve", true, Map.of("context_chars", 5000)))));
        when(agentRepository.findById(agent.getId())).thenReturn(Optional.of(agent));
        when(vector.retrieve(agent.getId(), "dieu 11?", RagPipeline.MAX_BUDGET_CHUNKS)).thenReturn(List.of(
                chunk("Lan dat, chiem dat.", "luat.txt", 2, 0.2), chunk("Khac noi dung", "luat.txt", 0, 0.3)));
        // Doan #0 cung tep, cung so doan nhung noi dung khac (tep trung ten) -> khong ghep nham metadata.
        when(kbRepository.findChunkMetadata(eq(agent.getId()), any(), any())).thenReturn(List.of(
                meta("luat.txt", 2, "Lan dat, chiem dat.", "Luat > Chuong II > Dieu 11", "[\"Chuong II\", \"Dieu 11\"]", 432, 669),
                meta("luat.txt", 0, "noi dung cua tep trung ten", "Khac", null, 0, 10)));

        RetrievalTestResponse response = service.test(agent.getId(), principal(ownerId, UserRole.creator),
                new RetrievalTestRequest("dieu 11?", null));

        assertThat(response.topK()).isNull();
        assertThat(response.contextChars()).isEqualTo(5000);
        assertThat(response.distanceKind()).isEqualTo("cosine");
        assertThat(response.hits()).extracting(RetrievalTestResponse.Hit::rank).containsExactly(1, 2);
        RetrievalTestResponse.Hit first = response.hits().get(0);
        assertThat(first.context()).isEqualTo("Luat > Chuong II > Dieu 11");
        assertThat(first.headingPath()).containsExactly("Chuong II", "Dieu 11");
        assertThat(first.startChar()).isEqualTo(432);
        assertThat(first.endChar()).isEqualTo(669);
        assertThat(first.text()).isEqualTo("Lan dat, chiem dat.");
        RetrievalTestResponse.Hit second = response.hits().get(1);
        assertThat(second.context()).isNull();
        assertThat(second.headingPath()).isNull();
        assertThat(second.startChar()).isNull();
    }

    @Test
    void anExplicitTopKReplacesTheBudget() {
        agent.setRagConfig(new RagConfig(KbType.vector, new RagConfig.Chunking("structure", Map.of()), 5,
                List.of(new RagConfig.PipelineStep("retrieve", true, Map.of("context_chars", 5000)))));
        when(agentRepository.findById(agent.getId())).thenReturn(Optional.of(agent));
        when(vector.retrieve(agent.getId(), "x", 4)).thenReturn(List.of());

        RetrievalTestResponse response = service.test(agent.getId(), principal(ownerId, UserRole.creator),
                new RetrievalTestRequest("x", 4));

        assertThat(response.topK()).isEqualTo(4);
        assertThat(response.contextChars()).isNull();
    }

    @Test
    void adminMayTestAnyAgent() {
        agent.setRagConfig(config(KbType.vector, 5));
        when(agentRepository.findById(agent.getId())).thenReturn(Optional.of(agent));
        when(vector.retrieve(any(), anyString(), anyInt())).thenReturn(List.of());

        service.test(agent.getId(), principal(UUID.randomUUID(), UserRole.admin), new RetrievalTestRequest("x", null));

        verify(vector).retrieve(agent.getId(), "x", 5);
    }

    @Test
    void anotherCreatorOrAnonymousIsForbiddenAndNothingIsRetrieved() {
        when(agentRepository.findById(agent.getId())).thenReturn(Optional.of(agent));

        assertThatThrownBy(() -> service.test(agent.getId(), principal(UUID.randomUUID(), UserRole.creator),
                new RetrievalTestRequest("x", null))).isInstanceOf(ForbiddenActionException.class);
        assertThatThrownBy(() -> service.test(agent.getId(), principal(UUID.randomUUID(), UserRole.user),
                new RetrievalTestRequest("x", null))).isInstanceOf(ForbiddenActionException.class);
        assertThatThrownBy(() -> service.test(agent.getId(), null, new RetrievalTestRequest("x", null)))
                .isInstanceOf(ForbiddenActionException.class);

        verify(vector, never()).retrieve(any(), anyString(), any());
        verify(graph, never()).retrieve(any(), anyString(), any());
    }

    @Test
    void unknownAgentIsNotFound() {
        UUID id = UUID.randomUUID();
        when(agentRepository.findById(id)).thenReturn(Optional.empty());

        assertThatThrownBy(() -> service.test(id, principal(ownerId, UserRole.creator),
                new RetrievalTestRequest("x", null))).isInstanceOf(ResourceNotFoundException.class);
    }
}
