package com.conduit.backendgateway.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.anyList;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import com.conduit.backendgateway.adapter.ChatTurn;
import com.conduit.backendgateway.domain.rag.KbType;
import com.conduit.backendgateway.domain.rag.RagConfig;
import com.conduit.backendgateway.exception.ResourceNotFoundException;
import com.conduit.backendgateway.rag.AiServiceClient;
import com.conduit.backendgateway.rag.MemoryExtraction;
import com.conduit.backendgateway.rag.PipelineState;
import com.conduit.backendgateway.rag.QueryEmbedding;
import com.conduit.backendgateway.repository.UserAgentMemoryRepository;
import com.conduit.backendgateway.repository.UserAgentMemoryRepository.Memory;
import com.conduit.backendgateway.repository.UserAgentMemoryRepository.ScoredMemory;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;

/** K2: bo nho dai han - truy hoi, rut + gop muc trung, loi khong lam hong chat. Khong goi API. */
class UserMemoryServiceTest {

    private final UserAgentMemoryRepository repository = mock(UserAgentMemoryRepository.class);
    private final AiServiceClient ai = mock(AiServiceClient.class);
    private final List<Runnable> queued = new ArrayList<>();
    private final UserMemoryService service = new UserMemoryService(repository, ai, queued::add);
    private final UUID user = UUID.randomUUID();
    private final UUID agent = UUID.randomUUID();
    private final UUID message = UUID.randomUUID();

    private static List<Double> vector() {
        return new ArrayList<>(Collections.nCopies(1536, 0.01));
    }

    private static MemoryExtraction extraction(String... contents) {
        List<MemoryExtraction.Item> items = new ArrayList<>();
        for (String c : contents) {
            items.add(new MemoryExtraction.Item(c, vector()));
        }
        return new MemoryExtraction(items, "gpt-4o-mini", 100, 10, 8);
    }

    @Test
    void recallWithoutAnyMemoryNeverCallsEmbedding() {
        when(repository.count(user, agent)).thenReturn(0L);

        assertThat(service.recall(user, agent, "toi ten gi?", 3)).isEmpty();
        assertThat(service.recall(null, agent, "x", 3)).isEmpty();
        verifyNoInteractions(ai);
    }

    @Test
    void recallReturnsTopKOfThatUserAndAgent() {
        when(repository.count(user, agent)).thenReturn(4L);
        when(ai.embedQuery("toi ten gi?")).thenReturn(new QueryEmbedding("e", 3, vector()));
        when(repository.findNearest(eq(user), eq(agent), anyString(), eq(2))).thenReturn(List.of(
                new ScoredMemory(UUID.randomUUID(), "Nguoi dung ten Khoa", 0.2),
                new ScoredMemory(UUID.randomUUID(), "Nguoi dung hoc UIT", 0.4)));

        assertThat(service.recall(user, agent, "toi ten gi?", 2))
                .containsExactly("Nguoi dung ten Khoa", "Nguoi dung hoc UIT");
    }

    @Test
    void newMemoryIsInsertedAndNearDuplicateUpdatesTheOldOne() {
        UUID old = UUID.randomUUID();
        when(repository.findAll(user, agent)).thenReturn(List.of(
                new Memory(old, "Nguoi dung o Ha Noi", Instant.now(), Instant.now())));
        when(ai.extractMemories(anyList(), anyList()))
                .thenReturn(extraction("Nguoi dung o TP.HCM", "Nguoi dung thich Python"));
        when(repository.findNearest(eq(user), eq(agent), anyString(), eq(1)))
                .thenReturn(List.of(new ScoredMemory(old, "Nguoi dung o Ha Noi", 0.05)))  // trung -> cap nhat
                .thenReturn(List.of(new ScoredMemory(old, "Nguoi dung o TP.HCM", 0.6)));  // khac -> them

        service.afterTurn(user, agent, "Minh moi chuyen vao TP.HCM, minh thich Python", "OK", message);
        assertThat(queued).hasSize(1);
        verifyNoInteractions(ai); // chay nen
        queued.get(0).run();

        @SuppressWarnings("unchecked")
        ArgumentCaptor<List<ChatTurn>> exchange = ArgumentCaptor.forClass(List.class);
        verify(ai).extractMemories(exchange.capture(), eq(List.of("Nguoi dung o Ha Noi")));
        assertThat(exchange.getValue()).extracting(ChatTurn::role).containsExactly("user", "assistant");
        verify(repository).update(eq(old), eq(user), eq(agent), eq("Nguoi dung o TP.HCM"), anyString(), eq(message));
        verify(repository).insert(eq(user), eq(agent), eq("Nguoi dung thich Python"), anyString(), eq(message));
        verify(repository).trimOldest(user, agent, UserMemoryService.MAX_MEMORIES_PER_AGENT);
    }

    @Test
    void invalidItemsAreSkippedAndNothingNewMeansNoTrim() {
        when(ai.extractMemories(anyList(), anyList())).thenReturn(new MemoryExtraction(List.of(
                new MemoryExtraction.Item("  ", vector()),
                new MemoryExtraction.Item("thieu vector", List.of(0.1))), "m", 1, 1, 1));

        service.extractAndStore(user, agent, "xin chao", null, message);

        verify(repository, never()).insert(any(), any(), anyString(), anyString(), any());
        verify(repository, never()).trimOldest(any(), any(), anyInt());
    }

    @Test
    void extractionFailureNeverEscapes() {
        when(ai.extractMemories(anyList(), anyList())).thenThrow(new IllegalStateException("ai-service down"));

        service.afterTurn(user, agent, "Minh ten Khoa", "Chao", message);
        queued.get(0).run(); // khong nem loi

        verify(repository, never()).insert(any(), any(), anyString(), anyString(), any());
    }

    @Test
    void queueFailureDoesNotBreakTheChat() {
        UserMemoryService broken = new UserMemoryService(repository, ai, r -> {
            throw new IllegalStateException("executor down");
        });

        broken.afterTurn(user, agent, "Minh ten Khoa", "Chao", message); // khong nem loi
        broken.afterTurn(user, agent, "  ", "Chao", message);
    }

    @Test
    void deletingAnotherUsersMemoryIs404() {
        when(repository.delete(any(), eq(user), eq(agent))).thenReturn(0);

        assertThatThrownBy(() -> service.delete(user, agent, UUID.randomUUID()))
                .isInstanceOf(ResourceNotFoundException.class);
    }

    @Test
    void extractionRunsOnlyForAgentsWithRecallMemoryOn() {
        RagConfig.Chunking chunking = new RagConfig.Chunking("auto", Map.of());
        RagConfig on = new RagConfig(KbType.vector, chunking, null, List.of(
                new RagConfig.PipelineStep("recall_memory", true), new RagConfig.PipelineStep("build_context", true)));
        RagConfig off = new RagConfig(KbType.vector, chunking, null, List.of(
                new RagConfig.PipelineStep("recall_memory", false), new RagConfig.PipelineStep("retrieve", true)));

        assertThat(UserMemoryService.enabledFor(on)).isTrue();
        assertThat(UserMemoryService.enabledFor(off)).isFalse();
        assertThat(UserMemoryService.enabledFor(null)).isFalse();
        assertThat(UserMemoryService.enabledFor(new RagConfig(KbType.vector, chunking, null, null))).isFalse();
    }

    @Test
    void recallStepOnlyRunsInsideAChat() {
        UserMemoryService memory = mock(UserMemoryService.class);
        RecallMemoryStep step = new RecallMemoryStep(memory);
        when(memory.recall(user, agent, "cau hoi", 2)).thenReturn(List.of("Nguoi dung ten Khoa"));

        PipelineState creatorTest = new PipelineState(agent, null, "cau hoi", List.of());
        step.apply(creatorTest, Map.of("top_k", 2));
        PipelineState chat = new PipelineState(agent, null, "cau hoi", List.of(), user, UUID.randomUUID());
        step.apply(chat, Map.of("top_k", 2));

        assertThat(creatorTest.memories()).isEmpty();
        assertThat(chat.memories()).containsExactly("Nguoi dung ten Khoa");
        verify(memory, never()).recall(eq(null), any(), any(), anyInt());
    }
}
