package com.conduit.backendgateway.service;

import com.conduit.backendgateway.adapter.ChatTurn;
import com.conduit.backendgateway.domain.rag.RagConfig;
import com.conduit.backendgateway.domain.rag.RagConfigOptions;
import com.conduit.backendgateway.exception.ResourceNotFoundException;
import com.conduit.backendgateway.rag.AiServiceClient;
import com.conduit.backendgateway.rag.MemoryExtraction;
import com.conduit.backendgateway.rag.QueryEmbedding;
import com.conduit.backendgateway.repository.UserAgentMemoryRepository;
import com.conduit.backendgateway.repository.UserAgentMemoryRepository.Memory;
import com.conduit.backendgateway.repository.UserAgentMemoryRepository.ScoredMemory;
import jakarta.annotation.PreDestroy;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.Executor;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

/**
 * K2 - bo nho dai han: thong tin ben ve NGUOI DUNG ma MOT agent ghi nho qua cac hoi thoai.
 *
 * <ul>
 *   <li><b>Ghi:</b> sau moi luot chat thanh cong cua agent BAT module {@code recall_memory}, chay nen ai-service
 *       /memory/extract (gpt-4o-mini + embedding). Muc moi giong muc cu (cosine similarity &gt; 0,9, tuc khoang cach
 *       &lt; 0,1) thi CAP NHAT muc cu, khong them. Toi da {@link #MAX_MEMORIES_PER_AGENT} muc moi cap
 *       (user, agent), vuot thi bo muc lau khong cap nhat nhat. Agent khong bat recall_memory thi khong rut (bo nho
 *       khong bao gio duoc dung -> khong ton them luot LLM).</li>
 *   <li><b>Doc:</b> {@link #recall} lay top-k muc gan cau hoi cho module recall_memory.</li>
 *   <li>Loi o bat ky buoc nao chi ghi log: khong bao gio lam hong luot chat. Token chi ghi log, khong tru credit.</li>
 * </ul>
 * Co lap: moi truy van loc theo CA user_id va agent_id; ca hai lay tu phia server.
 */
@Service
public class UserMemoryService {

    private static final Logger log = LoggerFactory.getLogger(UserMemoryService.class);

    /** Khoang cach cosine toi da de coi hai muc la mot (similarity &gt; 0,9). */
    static final double DUPLICATE_MAX_DISTANCE = 0.1;
    static final int MAX_MEMORIES_PER_AGENT = 50;
    /** So muc da biet gui kem khi rut (de mo hinh bo qua muc trung, viet ban cap nhat). */
    static final int KNOWN_FOR_EXTRACTION = 20;

    private final UserAgentMemoryRepository repository;
    private final AiServiceClient aiServiceClient;
    private final Executor executor;

    @Autowired
    public UserMemoryService(UserAgentMemoryRepository repository, AiServiceClient aiServiceClient) {
        this(repository, aiServiceClient, newExtractionExecutor());
    }

    UserMemoryService(UserAgentMemoryRepository repository, AiServiceClient aiServiceClient, Executor executor) {
        this.repository = repository;
        this.aiServiceClient = aiServiceClient;
        this.executor = executor;
    }

    // ---- doc ---------------------------------------------------------------------------------------------------

    /** Top-k muc gan cau hoi nhat cua DUNG (user, agent). Rong khi chua co muc nao (khong goi embedding). */
    public List<String> recall(UUID userId, UUID agentId, String query, int k) {
        if (userId == null || agentId == null || query == null || query.isBlank() || k <= 0) {
            return List.of();
        }
        if (repository.count(userId, agentId) == 0) {
            return List.of();
        }
        QueryEmbedding embedding = aiServiceClient.embedQuery(query);
        if (embedding == null || embedding.embedding() == null
                || embedding.embedding().size() != KnowledgeBaseIngestionService.EMBEDDING_DIMENSIONS) {
            throw new IllegalStateException("ai-service returned an invalid query embedding");
        }
        List<ScoredMemory> found = repository.findNearest(userId, agentId,
                KnowledgeBaseIngestionService.toVectorLiteral(embedding.embedding()), k);
        log.info("Memory recall: user={} agent={} memories={} prompt_tokens={}",
                userId, agentId, found.size(), embedding.promptTokens());
        return found.stream().map(ScoredMemory::content).toList();
    }

    public List<Memory> list(UUID userId, UUID agentId) {
        return repository.findAll(userId, agentId);
    }

    public void delete(UUID userId, UUID agentId, UUID memoryId) {
        if (repository.delete(memoryId, userId, agentId) == 0) {
            // Muc cua nguoi khac/agent khac cung 404: khong lo muc do co ton tai.
            throw new ResourceNotFoundException("Memory not found");
        }
    }

    public int deleteAll(UUID userId, UUID agentId) {
        return repository.deleteAll(userId, agentId);
    }

    // ---- ghi ---------------------------------------------------------------------------------------------------

    /** Agent co bat module recall_memory khong (chi khi do moi rut bo nho sau moi luot). */
    public static boolean enabledFor(RagConfig config) {
        if (config == null || config.pipeline() == null) {
            return false;
        }
        return config.pipeline().stream().anyMatch(s -> s.enabled()
                && "recall_memory".equals(RagConfigOptions.STEP_ALIASES.getOrDefault(s.step(), s.step())));
    }

    /** Sau luot chat thanh cong: xep viec rut bo nho chay nen. Khong nem loi ra ngoai. */
    public void afterTurn(UUID userId, UUID agentId, String userMessage, String assistantReply, UUID sourceMessageId) {
        if (userId == null || agentId == null || userMessage == null || userMessage.isBlank()) {
            return;
        }
        try {
            executor.execute(() -> extractAndStore(userId, agentId, userMessage, assistantReply, sourceMessageId));
        } catch (RejectedExecutionException e) {
            log.warn("Memory extraction queue full, skipped: user={} agent={}", userId, agentId);
        } catch (RuntimeException e) {
            // Luot chat da tra loi xong: khong de loi bo nho lam hong phan hoi.
            log.warn("Memory extraction could not be queued: user={} agent={}", userId, agentId, e);
        }
    }

    void extractAndStore(UUID userId, UUID agentId, String userMessage, String assistantReply, UUID sourceMessageId) {
        try {
            List<String> known = repository.findAll(userId, agentId).stream()
                    .limit(KNOWN_FOR_EXTRACTION).map(Memory::content).toList();
            List<ChatTurn> exchange = assistantReply == null
                    ? List.of(new ChatTurn("user", userMessage))
                    : List.of(new ChatTurn("user", userMessage), new ChatTurn("assistant", assistantReply));
            MemoryExtraction result = aiServiceClient.extractMemories(exchange, known);
            if (result == null || result.memories() == null) {
                throw new IllegalStateException("ai-service returned no memory list");
            }
            int added = 0;
            int merged = 0;
            for (MemoryExtraction.Item item : result.memories()) {
                if (item == null || item.content() == null || item.content().isBlank() || item.embedding() == null
                        || item.embedding().size() != KnowledgeBaseIngestionService.EMBEDDING_DIMENSIONS) {
                    continue;
                }
                String vector = KnowledgeBaseIngestionService.toVectorLiteral(item.embedding());
                List<ScoredMemory> nearest = repository.findNearest(userId, agentId, vector, 1);
                if (!nearest.isEmpty() && nearest.get(0).distance() < DUPLICATE_MAX_DISTANCE) {
                    repository.update(nearest.get(0).id(), userId, agentId, item.content().strip(), vector,
                            sourceMessageId);
                    merged++;
                } else {
                    repository.insert(userId, agentId, item.content().strip(), vector, sourceMessageId);
                    added++;
                }
            }
            if (added > 0) {
                repository.trimOldest(userId, agentId, MAX_MEMORIES_PER_AGENT);
            }
            log.info("Memory extraction: user={} agent={} added={} merged={} model={} prompt_tokens={} "
                            + "completion_tokens={} embedding_tokens={}", userId, agentId, added, merged, result.model(),
                    result.promptTokens(), result.completionTokens(), result.embeddingTokens());
        } catch (RuntimeException e) {
            log.warn("Memory extraction failed, chat unaffected: user={} agent={}", userId, agentId, e);
        }
    }

    private static ExecutorService newExtractionExecutor() {
        // 1 luong: cac luot cua cung nguoi dung xu ly tuan tu -> kiem trung khong bi hai luot chen nhau.
        return new ThreadPoolExecutor(1, 1, 0, TimeUnit.SECONDS, new ArrayBlockingQueue<>(100), runnable -> {
            Thread thread = new Thread(runnable, "memory-extract");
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
