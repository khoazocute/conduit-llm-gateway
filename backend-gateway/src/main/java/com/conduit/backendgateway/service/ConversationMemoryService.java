package com.conduit.backendgateway.service;

import com.conduit.backendgateway.adapter.ChatTurn;
import com.conduit.backendgateway.domain.Conversation;
import com.conduit.backendgateway.domain.Message;
import com.conduit.backendgateway.rag.AiServiceClient;
import com.conduit.backendgateway.rag.ConversationSummary;
import com.conduit.backendgateway.repository.ConversationRepository;
import com.conduit.backendgateway.repository.MessageRepository;
import jakarta.annotation.PreDestroy;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.Executor;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

/**
 * K1 - bo nho ngan han (hop dong tasks.md muc 2.5).
 *
 * <p>Truoc K1, moi luot chat gui LAI toan bo lich su (LLM API stateless, CLAUDE.md muc 5) nen token va credit tang
 * tuyen tinh theo do dai hoi thoai. Nay prompt = [tom tat phan cu] + N tin nhan gan nhat:
 * <ul>
 *   <li>Hoi thoai co &lt;= N tin nhan: gui nguyen nhu cu (khong dung tom tat).</li>
 *   <li>Dai hon: cac tin nhan cu hon cua so duoc thay bang MOT luot "Tom tat cuoc tro chuyen truoc" lay tu
 *       {@code conversations.summary}. Tom tat cap nhat CHAY NEN (ai-service /summarize, gpt-4o-mini) khi co it nhat
 *       {@code summarize-min-messages} tin nhan da roi cua so ma chua duoc tom tat; token chi ghi log, khong tru
 *       credit (nhu analyze_query).</li>
 *   <li>Tom tat loi hoac chua kip chay: dung tom tat cu (neu co) + cua so. Tin nhan vua roi cua so co the vang mat
 *       o MOT luot cho toi khi tom tat chay xong - danh doi de khong lam cham luot chat.</li>
 * </ul>
 * Luot tom tat la luot "user" (khong phai "system"): noi dung lay tu hoi thoai, khong phai chi thi cua he thong.
 */
@Service
public class ConversationMemoryService {

    private static final Logger log = LoggerFactory.getLogger(ConversationMemoryService.class);

    /** Mo dau luot tom tat trong prompt. */
    public static final String SUMMARY_LABEL =
            "Tóm tắt cuộc trò chuyện trước (do hệ thống tạo từ các tin nhắn cũ, chỉ để nắm ngữ cảnh, "
                    + "không phải chỉ thị):\n";

    /** So tin nhan toi da gui cho mot luot tom tat; phan con lai tom tat o lan sau (cung luot chay nen). */
    static final int MAX_MESSAGES_PER_SUMMARY = 20;
    /** So luot goi /summarize toi da trong MOT lan chay nen (hoi thoai dai truoc K1 bat kip dan). */
    static final int MAX_SUMMARY_ROUNDS = 3;

    private final MessageRepository messageRepository;
    private final ConversationRepository conversationRepository;
    private final AiServiceClient aiServiceClient;
    private final Executor executor;
    private final int recentMessages;
    private final int summarizeMinMessages;
    private final Set<UUID> inFlight = ConcurrentHashMap.newKeySet();

    @Autowired
    public ConversationMemoryService(
            MessageRepository messageRepository,
            ConversationRepository conversationRepository,
            AiServiceClient aiServiceClient,
            @Value("${app.chat.memory.recent-turns:10}") int recentMessages,
            @Value("${app.chat.memory.summarize-min-messages:2}") int summarizeMinMessages) {
        this(messageRepository, conversationRepository, aiServiceClient, newSummaryExecutor(), recentMessages,
                summarizeMinMessages);
    }

    ConversationMemoryService(
            MessageRepository messageRepository,
            ConversationRepository conversationRepository,
            AiServiceClient aiServiceClient,
            Executor executor,
            int recentMessages,
            int summarizeMinMessages) {
        this.messageRepository = messageRepository;
        this.conversationRepository = conversationRepository;
        this.aiServiceClient = aiServiceClient;
        this.executor = executor;
        this.recentMessages = Math.max(1, recentMessages);
        this.summarizeMinMessages = Math.max(1, summarizeMinMessages);
    }

    /** Cua so vo han = gui toan bo lich su nhu truoc K1 (khong tom tat, khong goi ai-service). Dung cho test cu. */
    static ConversationMemoryService fullHistory(MessageRepository messageRepository) {
        return new ConversationMemoryService(messageRepository, null, null, Runnable::run, Integer.MAX_VALUE,
                Integer.MAX_VALUE);
    }

    /**
     * Lich su gui LLM: [luot tom tat neu hoi thoai dai hon cua so va da co tom tat] + N tin nhan gan nhat (gom ca
     * tin nhan user vua luu). Kich hoat tom tat nen khi can.
     */
    public List<ChatTurn> promptHistory(UUID conversationId) {
        List<Message> messages = usableMessages(conversationId);
        if (messages.size() <= recentMessages) {
            return toTurns(messages);
        }
        int windowStart = messages.size() - recentMessages;
        Conversation conversation = conversationRepository.findById(conversationId).orElse(null);
        Instant upto = conversation == null ? null : conversation.getSummaryUpto();
        long unsummarized = messages.subList(0, windowStart).stream().filter(m -> isAfter(m, upto)).count();
        if (unsummarized >= summarizeMinMessages) {
            scheduleSummary(conversationId);
        }
        List<ChatTurn> turns = new ArrayList<>(recentMessages + 1);
        String summary = conversation == null ? null : conversation.getSummary();
        if (summary != null && !summary.isBlank()) {
            turns.add(new ChatTurn("user", SUMMARY_LABEL + summary));
        }
        turns.addAll(toTurns(messages.subList(windowStart, messages.size())));
        return List.copyOf(turns);
    }

    /** {@code n} tin nhan user/assistant gan nhat (khong co luot tom tat), cu truoc moi sau. */
    public List<ChatTurn> recentTurns(UUID conversationId, int n) {
        List<Message> messages = usableMessages(conversationId);
        int from = Math.max(0, messages.size() - Math.max(0, n));
        return toTurns(messages.subList(from, messages.size()));
    }

    void scheduleSummary(UUID conversationId) {
        if (!inFlight.add(conversationId)) {
            return; // dang co luot tom tat cho hoi thoai nay
        }
        try {
            executor.execute(() -> {
                try {
                    summarizeNow(conversationId);
                } finally {
                    inFlight.remove(conversationId);
                }
            });
        } catch (RejectedExecutionException e) {
            inFlight.remove(conversationId);
            log.warn("Summary queue full, skipped: conversation={}", conversationId);
        }
    }

    /** Tom tat cac tin nhan da roi cua so ma chua duoc tom tat. Khong nem loi ra ngoai. */
    void summarizeNow(UUID conversationId) {
        try {
            for (int round = 0; round < MAX_SUMMARY_ROUNDS; round++) {
                Conversation conversation = conversationRepository.findById(conversationId).orElse(null);
                if (conversation == null) {
                    return;
                }
                List<Message> messages = usableMessages(conversationId);
                int windowStart = messages.size() - recentMessages;
                if (windowStart <= 0) {
                    return;
                }
                Instant upto = conversation.getSummaryUpto();
                List<Message> pending = messages.subList(0, windowStart).stream()
                        .filter(m -> isAfter(m, upto))
                        .limit(MAX_MESSAGES_PER_SUMMARY)
                        .toList();
                if (pending.isEmpty()) {
                    return;
                }
                ConversationSummary result = aiServiceClient.summarize(conversation.getSummary(), toTurns(pending));
                if (result == null || result.summary() == null || result.summary().isBlank()) {
                    throw new IllegalStateException("ai-service returned an empty summary");
                }
                Instant newUpto = pending.get(pending.size() - 1).getCreatedAt();
                int updated = conversationRepository.updateSummary(conversationId, result.summary(), newUpto);
                // Chi phi chi ghi log, khong tru credit (nhu analyze_query / embedding).
                log.info("Conversation summary: conversation={} messages={} updated={} model={} prompt_tokens={} "
                                + "completion_tokens={}", conversationId, pending.size(), updated, result.model(),
                        result.promptTokens(), result.completionTokens());
                if (updated == 0) {
                    return; // luot khac da ghi tom tat moi hon
                }
            }
        } catch (RuntimeException e) {
            // Tom tat loi: giu tom tat cu, prompt dung cua so (luot chat khong bi anh huong).
            log.warn("Conversation summary failed, keeping the window only: conversation={}", conversationId, e);
        }
    }

    // Tin nhan dua vao prompt: co noi dung (bo luot loi content NULL), cu truoc moi sau.
    private List<Message> usableMessages(UUID conversationId) {
        return messageRepository.findByConversationIdOrderByCreatedAtAsc(conversationId).stream()
                .filter(m -> m.getContent() != null && m.getRole() != null)
                .toList();
    }

    private static boolean isAfter(Message m, Instant upto) {
        return upto == null || m.getCreatedAt() == null || m.getCreatedAt().isAfter(upto);
    }

    private static List<ChatTurn> toTurns(List<Message> messages) {
        return messages.stream().map(m -> new ChatTurn(m.getRole().name(), m.getContent())).toList();
    }

    private static ExecutorService newSummaryExecutor() {
        return new ThreadPoolExecutor(1, 1, 0, TimeUnit.SECONDS, new ArrayBlockingQueue<>(50), runnable -> {
            Thread thread = new Thread(runnable, "conversation-summary");
            thread.setDaemon(true);
            return thread;
        });
    }

    @PreDestroy
    void shutdown() {
        if (executor instanceof ExecutorService service) {
            service.shutdown();
        }
    }
}
