package com.conduit.backendgateway.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyList;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import com.conduit.backendgateway.adapter.ChatTurn;
import com.conduit.backendgateway.domain.Conversation;
import com.conduit.backendgateway.domain.Message;
import com.conduit.backendgateway.domain.enums.MessageRole;
import com.conduit.backendgateway.rag.AiServiceClient;
import com.conduit.backendgateway.rag.ConversationSummary;
import com.conduit.backendgateway.repository.ConversationRepository;
import com.conduit.backendgateway.repository.MessageRepository;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;

/** K1: cua so N tin nhan gan nhat + tom tat cuon chieu. Khong goi API: ai-service la mock, executor chay tay. */
class ConversationMemoryServiceTest {

    private static final int WINDOW = 4;
    private static final Instant T0 = Instant.parse("2026-12-10T00:00:00Z");

    private final MessageRepository messageRepository = mock(MessageRepository.class);
    private final ConversationRepository conversationRepository = mock(ConversationRepository.class);
    private final AiServiceClient ai = mock(AiServiceClient.class);
    private final List<Runnable> queued = new ArrayList<>();
    private final UUID conversationId = UUID.randomUUID();
    private final Conversation conversation = new Conversation();
    private final List<Message> messages = new ArrayList<>();

    private ConversationMemoryService memory;

    @BeforeEach
    void setUp() {
        memory = new ConversationMemoryService(messageRepository, conversationRepository, ai, queued::add, WINDOW, 2);
        conversation.setId(conversationId);
        when(conversationRepository.findById(conversationId)).thenReturn(Optional.of(conversation));
        when(messageRepository.findByConversationIdOrderByCreatedAtAsc(conversationId)).thenReturn(messages);
    }

    /** Them n tin nhan xen ke user/assistant, moi tin cach nhau 1 giay; tin thu i co noi dung "m{i}". */
    private void addMessages(int n) {
        for (int i = 0; i < n; i++) {
            int index = messages.size();
            Message m = new Message();
            m.setConversationId(conversationId);
            m.setRole(index % 2 == 0 ? MessageRole.user : MessageRole.assistant);
            m.setContent("m" + index);
            m.setCreatedAt(T0.plusSeconds(index));
            messages.add(m);
        }
    }

    private static List<String> contents(List<ChatTurn> turns) {
        return turns.stream().map(ChatTurn::content).toList();
    }

    @Test
    void shortConversationIsSentWholeWithoutSummaryOrAiCall() {
        addMessages(WINDOW);

        List<ChatTurn> turns = memory.promptHistory(conversationId);

        assertThat(contents(turns)).containsExactly("m0", "m1", "m2", "m3");
        assertThat(turns.get(0).role()).isEqualTo("user");
        assertThat(queued).isEmpty();
        verifyNoInteractions(ai);
    }

    @Test
    void failedTurnsWithoutContentAreSkipped() {
        addMessages(2);
        Message failed = new Message();
        failed.setRole(MessageRole.assistant);
        failed.setCreatedAt(T0.plusSeconds(10));
        messages.add(failed);

        assertThat(contents(memory.promptHistory(conversationId))).containsExactly("m0", "m1");
    }

    @Test
    void longConversationSendsSummaryThenOnlyTheWindow() {
        addMessages(8);
        conversation.setSummary("Nguoi dung hoi hoc phi.");
        conversation.setSummaryUpto(T0.plusSeconds(3)); // m0..m3 da tom tat, khong con gi cho

        List<ChatTurn> turns = memory.promptHistory(conversationId);

        assertThat(turns).hasSize(WINDOW + 1);
        assertThat(turns.get(0).role()).isEqualTo("user");
        assertThat(turns.get(0).content()).startsWith(ConversationMemoryService.SUMMARY_LABEL)
                .endsWith("Nguoi dung hoi hoc phi.");
        assertThat(contents(turns.subList(1, turns.size()))).containsExactly("m4", "m5", "m6", "m7");
        assertThat(queued).as("khong co tin nao roi cua so ma chua tom tat -> khong goi /summarize").isEmpty();
    }

    @Test
    void messagesLeavingTheWindowTriggerOneBackgroundSummary() {
        addMessages(7); // m0..m2 roi cua so, chua co tom tat

        List<ChatTurn> turns = memory.promptHistory(conversationId);
        memory.promptHistory(conversationId); // luot thu hai trong luc luot dau chua chay: khong xep them

        assertThat(contents(turns)).containsExactly("m3", "m4", "m5", "m6"); // chua co tom tat: chi cua so
        assertThat(queued).hasSize(1);
        verifyNoInteractions(ai); // chay nen, khong chan luot chat

        when(ai.summarize(eq(null), anyList())).thenReturn(new ConversationSummary("TOM TAT", "gpt-4o-mini", 90, 15));
        // Gia lap DB: ghi tom tat vao hoi thoai -> vong sau thay het viec va dung.
        when(conversationRepository.updateSummary(any(), any(), any())).thenAnswer(inv -> {
            conversation.setSummary(inv.getArgument(1));
            conversation.setSummaryUpto(inv.getArgument(2));
            return 1;
        });
        queued.get(0).run();

        @SuppressWarnings("unchecked")
        ArgumentCaptor<List<ChatTurn>> sent = ArgumentCaptor.forClass(List.class);
        verify(ai).summarize(eq(null), sent.capture());
        assertThat(contents(sent.getValue())).containsExactly("m0", "m1", "m2");
        verify(conversationRepository).updateSummary(conversationId, "TOM TAT", T0.plusSeconds(2));
    }

    @Test
    void oneMessageBelowTheThresholdDoesNotTriggerASummary() {
        addMessages(WINDOW + 1); // chi m0 roi cua so, nguong la 2

        memory.promptHistory(conversationId);

        assertThat(queued).isEmpty();
    }

    @Test
    void summaryUpdateSendsThePreviousSummaryAndOnlyUnsummarizedMessages() {
        addMessages(10); // m0..m5 ngoai cua so
        conversation.setSummary("Tom tat cu");
        conversation.setSummaryUpto(T0.plusSeconds(2)); // m0..m2 da tom tat
        when(ai.summarize(eq("Tom tat cu"), anyList())).thenReturn(new ConversationSummary("Tom tat moi", "m", 1, 1));
        when(conversationRepository.updateSummary(any(), any(), any())).thenReturn(0); // luot khac vuot truoc

        memory.summarizeNow(conversationId);

        @SuppressWarnings("unchecked")
        ArgumentCaptor<List<ChatTurn>> sent = ArgumentCaptor.forClass(List.class);
        verify(ai).summarize(eq("Tom tat cu"), sent.capture());
        assertThat(contents(sent.getValue())).containsExactly("m3", "m4", "m5");
        verify(conversationRepository).updateSummary(conversationId, "Tom tat moi", T0.plusSeconds(5));
    }

    @Test
    void summaryFailureKeepsTheOldSummaryAndTheChatStillGetsTheWindow() {
        addMessages(8);
        conversation.setSummary("Tom tat cu");
        conversation.setSummaryUpto(T0.plusSeconds(1));
        when(ai.summarize(any(), anyList())).thenThrow(new IllegalStateException("ai-service down"));

        List<ChatTurn> turns = memory.promptHistory(conversationId);
        queued.get(0).run(); // khong nem loi ra ngoai

        verify(conversationRepository, never()).updateSummary(any(), any(), any());
        assertThat(contents(turns)).containsExactly(
                ConversationMemoryService.SUMMARY_LABEL + "Tom tat cu", "m4", "m5", "m6", "m7");
        // Lan sau van xep duoc (khoa "dang chay" da nha ra).
        memory.promptHistory(conversationId);
        assertThat(queued).hasSize(2);
    }

    @Test
    void emptySummaryFromAiServiceIsIgnored() {
        addMessages(8);
        when(ai.summarize(any(), anyList())).thenReturn(new ConversationSummary("  ", "m", 1, 1));

        memory.summarizeNow(conversationId);

        verify(conversationRepository, never()).updateSummary(any(), any(), any());
    }

    @Test
    void recentTurnsReturnsTheLastNWithoutSummary() {
        addMessages(6);
        conversation.setSummary("Tom tat");

        assertThat(contents(memory.recentTurns(conversationId, 3))).containsExactly("m3", "m4", "m5");
        assertThat(contents(memory.recentTurns(conversationId, 50))).hasSize(6);
        assertThat(memory.recentTurns(conversationId, 0)).isEmpty();
    }

    @Test
    void fullHistoryModeSendsEverythingLikeBeforeK1() {
        addMessages(30);

        List<ChatTurn> turns = ConversationMemoryService.fullHistory(messageRepository).promptHistory(conversationId);

        assertThat(turns).hasSize(30);
    }
}
