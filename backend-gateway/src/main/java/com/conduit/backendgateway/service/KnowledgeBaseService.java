package com.conduit.backendgateway.service;

import com.conduit.backendgateway.domain.Agent;
import com.conduit.backendgateway.domain.Conversation;
import com.conduit.backendgateway.domain.KnowledgeBase;
import com.conduit.backendgateway.domain.rag.ChunkingUsed;
import com.conduit.backendgateway.domain.rag.KbType;
import com.conduit.backendgateway.domain.rag.RagConfig;
import com.conduit.backendgateway.domain.enums.KbStatus;
import com.conduit.backendgateway.dto.knowledgebase.KnowledgeBaseResponse;
import com.conduit.backendgateway.exception.ForbiddenActionException;
import com.conduit.backendgateway.exception.InvalidKnowledgeFileException;
import com.conduit.backendgateway.exception.KnowledgeFileBusyException;
import com.conduit.backendgateway.exception.KnowledgeFileDeleteException;
import com.conduit.backendgateway.rag.AiServiceClient;
import com.conduit.backendgateway.exception.ResourceNotFoundException;
import com.conduit.backendgateway.repository.AgentRepository;
import com.conduit.backendgateway.repository.KnowledgeBaseRepository;
import com.conduit.backendgateway.storage.ObjectStorage;
import jakarta.annotation.PreDestroy;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.Executor;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.web.multipart.MultipartFile;

// RAG (Should-have) TASK-57a: creator tai file PDF/TXT cho agent CUA MINH -> luu kho S3 ->
// chia doan + embedding chay nen -> kb_chunks. ABAC: chi chu agent tai len, xem va xoa duoc (K4).
@Service
public class KnowledgeBaseService {

    private static final Logger log = LoggerFactory.getLogger(KnowledgeBaseService.class);
    private static final int MAX_FILE_NAME_LENGTH = 255;

    /** K3: so file toi da nguoi dung dinh kem trong MOT hoi thoai. */
    static final int MAX_CONVERSATION_FILES = 5;

    /**
     * K3: file nguoi dung dinh kem LUON nap vao pgvector bang cach cat tu dong (K4), khong theo rag_config cua agent
     * (agent graph khong ap cho file nguoi dung: graph ton LLM moi doan va theo agent_id, khong theo hoi thoai).
     * Gioi han 200 doan/file do ai-service chan (MAX_CHUNKS) TRUOC khi goi embedding.
     */
    public static final RagConfig CONVERSATION_FILE_CONFIG = new RagConfig(KbType.vector,
            new RagConfig.Chunking(KnowledgeBaseIngestionService.AUTO_METHOD, Map.of("chunk_size", 1000, "overlap", 0)),
            null, null);

    private final AgentRepository agentRepository;
    private final KnowledgeBaseRepository knowledgeBaseRepository;
    private final ObjectStorage objectStorage;
    private final KnowledgeBaseIngestionService ingestionService;
    private final AiServiceClient aiServiceClient;
    private final ConversationService conversationService;
    private final Executor executor;
    private final long maxFileBytes;

    // Executor rieng, KHONG khai bao thanh bean: mot bean Executor bat ky co the lam Spring Boot bo
    // applicationTaskExecutor mac dinh. 2 luong, hang doi 20 - du cho vai file nho.
    @Autowired
    public KnowledgeBaseService(
            AgentRepository agentRepository,
            KnowledgeBaseRepository knowledgeBaseRepository,
            ObjectStorage objectStorage,
            KnowledgeBaseIngestionService ingestionService,
            AiServiceClient aiServiceClient,
            ConversationService conversationService,
            @Value("${app.knowledge-base.max-file-bytes:5242880}") long maxFileBytes) {
        this(agentRepository, knowledgeBaseRepository, objectStorage, ingestionService, aiServiceClient,
                conversationService, newIngestionExecutor(), maxFileBytes);
    }

    KnowledgeBaseService(
            AgentRepository agentRepository,
            KnowledgeBaseRepository knowledgeBaseRepository,
            ObjectStorage objectStorage,
            KnowledgeBaseIngestionService ingestionService,
            AiServiceClient aiServiceClient,
            ConversationService conversationService,
            Executor executor,
            long maxFileBytes) {
        this.agentRepository = agentRepository;
        this.knowledgeBaseRepository = knowledgeBaseRepository;
        this.objectStorage = objectStorage;
        this.ingestionService = ingestionService;
        this.aiServiceClient = aiServiceClient;
        this.conversationService = conversationService;
        this.executor = executor;
        this.maxFileBytes = maxFileBytes;
    }

    public KnowledgeBaseResponse upload(UUID agentId, UUID currentUserId, MultipartFile file) {
        Agent ownedAgent = requireOwnedAgent(agentId, currentUserId);
        // K4: chot kho + cach cat NGAY luc tai len (khong doi theo rag_config ve sau) - xoa file dua vao day.
        // Doc rag_config mot lan: luong nap nen dung DUNG cau hinh da ghi vao chunking_used.
        return storeAndIngest(agentId, null, "agents/" + agentId, file, ownedAgent.getRagConfig());
    }

    /**
     * K3: nguoi dung dinh kem file vao hoi thoai CUA MINH (getOwned: 404 khong co, 403 khong phai chu). File thuoc
     * agent cua hoi thoai (agent_id) va hoi thoai (conversation_id): chi truy hoi trong dung hoi thoai nay, khong vao
     * kho cua agent, creator khong thay. Toi da {@link #MAX_CONVERSATION_FILES} file moi hoi thoai.
     */
    public KnowledgeBaseResponse uploadToConversation(UUID conversationId, UUID currentUserId, MultipartFile file) {
        Conversation conversation = conversationService.getOwned(conversationId, currentUserId);
        if (knowledgeBaseRepository.countByConversationId(conversationId) >= MAX_CONVERSATION_FILES) {
            throw new InvalidKnowledgeFileException(
                    "A conversation can have at most " + MAX_CONVERSATION_FILES + " files");
        }
        return storeAndIngest(conversation.getAgentId(), conversationId, "conversations/" + conversationId, file,
                CONVERSATION_FILE_CONFIG);
    }

    public List<KnowledgeBaseResponse> listConversationFiles(UUID conversationId, UUID currentUserId) {
        conversationService.getOwned(conversationId, currentUserId);
        return knowledgeBaseRepository.findByConversationIdOrderByCreatedAtDesc(conversationId).stream()
                .map(KnowledgeBaseResponse::from)
                .toList();
    }

    /**
     * K3: xoa file dinh kem. Thu tu nhu K4 (kho vector, khong co phan do thi): kb_chunks -> S3 -> dong. kbId phai thuoc
     * DUNG hoi thoai nay (khong thi 404), dang processing -> 409.
     */
    public void deleteConversationFile(UUID conversationId, UUID knowledgeBaseId, UUID currentUserId) {
        conversationService.getOwned(conversationId, currentUserId);
        KnowledgeBase kb = knowledgeBaseRepository.findById(knowledgeBaseId)
                .filter(k -> conversationId.equals(k.getConversationId()))
                .orElseThrow(() -> new ResourceNotFoundException("Conversation file not found"));
        if (kb.getStatus() == KbStatus.processing) {
            throw new KnowledgeFileBusyException("File is still being processed, try again when it is ready or failed");
        }
        knowledgeBaseRepository.deleteChunks(kb.getId());
        try {
            objectStorage.delete(kb.getFileUrl());
        } catch (RuntimeException e) {
            throw new KnowledgeFileDeleteException("Could not delete the file from storage, please try again", e);
        }
        knowledgeBaseRepository.delete(kb);
        log.info("Conversation file deleted: conversation={} kb={}", conversationId, kb.getId());
    }

    // Kiem file -> luu S3 duoi keyPrefix -> dong knowledge_bases (processing) -> chia doan + embedding chay nen.
    private KnowledgeBaseResponse storeAndIngest(
            UUID agentId, UUID conversationId, String keyPrefix, MultipartFile file, RagConfig ragConfig) {
        String fileName = cleanFileName(file.getOriginalFilename());
        String extension = extensionOf(fileName);
        if (file.isEmpty()) {
            throw new InvalidKnowledgeFileException("File is empty");
        }
        if (file.getSize() > maxFileBytes) {
            throw new InvalidKnowledgeFileException("File is larger than " + maxFileBytes + " bytes");
        }
        byte[] data;
        try {
            data = file.getBytes();
        } catch (IOException e) {
            throw new UncheckedIOException("Could not read uploaded file", e);
        }

        String key = keyPrefix + "/" + UUID.randomUUID() + "/" + toKeySegment(fileName);
        String contentType = extension.equals(".pdf") ? "application/pdf" : "text/plain; charset=utf-8";
        String fileUrl = objectStorage.put(key, data, contentType);

        KnowledgeBase kb = new KnowledgeBase();
        kb.setAgentId(agentId);
        kb.setConversationId(conversationId);
        kb.setFileName(fileName);
        kb.setFileUrl(fileUrl);
        kb.setStatus(KbStatus.processing);
        kb.setChunkingUsed(ChunkingUsed.atUpload(ragConfig));
        kb = knowledgeBaseRepository.save(kb);

        UUID knowledgeBaseId = kb.getId();
        try {
            // TASK-80: agent co rag_config thi chia doan theo cau hinh do; khong co thi nhu cu.
            executor.execute(() -> {
                if (ragConfig == null) {
                    ingestionService.process(knowledgeBaseId, fileName, data);
                } else {
                    ingestionService.process(knowledgeBaseId, fileName, data, ragConfig);
                }
            });
        } catch (RejectedExecutionException e) {
            log.warn("Ingestion queue full, knowledge base marked failed: kb={}", knowledgeBaseId);
            ingestionService.markFailed(knowledgeBaseId);
            kb.setStatus(KbStatus.failed);
        }
        return KnowledgeBaseResponse.from(kb);
    }

    public List<KnowledgeBaseResponse> list(UUID agentId, UUID currentUserId) {
        requireOwnedAgent(agentId, currentUserId);
        return knowledgeBaseRepository.findByAgentIdAndConversationIdIsNullOrderByCreatedAtDesc(agentId).stream()
                .map(KnowledgeBaseResponse::from)
                .toList();
    }

    /**
     * K4: xoa MOT file kien thuc cua agent. Thu tu (docs/tasks/2026-12-07/tasks.md K4):
     * kb_chunks -> phan do thi (kho graph/hybrid) -> file goc tren S3 -> dong knowledge_bases.
     * <ul>
     *   <li>kb_chunks truoc: truy hoi vector ngung dung file ngay ca khi buoc sau loi.</li>
     *   <li>Dong knowledge_bases xoa CUOI: buoc giua loi (Neo4j/S3) thi dong van con, creator bam xoa lai; moi buoc
     *       deu idempotent (xoa lai 0 dong, graph/delete va S3 DeleteObject khong loi khi da mat).</li>
     *   <li>Dang processing -> 409: luong nap nen co the ghi doan/do thi SAU khi xoa, de lai du lieu mo coi.</li>
     * </ul>
     * kbId phai thuoc DUNG agentId (va la tai lieu cua agent, khong phai file buyer cua K3), neu khong -> 404, de
     * khong xoa cheo duoc file cua agent khac bang cach ghep agentId cua minh voi kbId cua nguoi khac.
     */
    public void delete(UUID agentId, UUID knowledgeBaseId, UUID currentUserId) {
        Agent agent = requireOwnedAgent(agentId, currentUserId);
        KnowledgeBase kb = knowledgeBaseRepository.findById(knowledgeBaseId)
                .filter(k -> agentId.equals(k.getAgentId()) && k.getConversationId() == null)
                .orElseThrow(() -> new ResourceNotFoundException("Knowledge base file not found"));
        if (kb.getStatus() == KbStatus.processing) {
            throw new KnowledgeFileBusyException("File is still being processed, try again when it is ready or failed");
        }

        knowledgeBaseRepository.deleteChunks(kb.getId());
        try {
            if (storedInGraph(kb, agent)) {
                aiServiceClient.graphDelete(agentId, kb.getId());
            }
            objectStorage.delete(kb.getFileUrl());
        } catch (RuntimeException e) {
            throw new KnowledgeFileDeleteException("Could not delete the file from storage, please try again", e);
        }
        knowledgeBaseRepository.delete(kb);
        log.info("Knowledge base file deleted: agent={} kb={}", agentId, kb.getId());
    }

    // File co phan trong Neo4j khong. File tu V9 tro di: theo kho ghi luc tai len. File cu (chunking_used NULL):
    // khong biet kho luc tai len, dung rag_config HIEN TAI (sai neu creator da doi kb_type sau khi tai len).
    static boolean storedInGraph(KnowledgeBase kb, Agent agent) {
        if (kb.getChunkingUsed() != null && kb.getChunkingUsed().kbType() != null) {
            return kb.getChunkingUsed().hasGraph();
        }
        RagConfig current = agent.getRagConfig();
        return current != null && ChunkingUsed.atUpload(current).hasGraph();
    }

    private Agent requireOwnedAgent(UUID agentId, UUID currentUserId) {
        Agent agent = agentRepository.findById(agentId)
                .orElseThrow(() -> new ResourceNotFoundException("Agent not found"));
        if (!agent.getCreatorId().equals(currentUserId)) {
            throw new ForbiddenActionException("You do not own this agent");
        }
        return agent;
    }

    // Chi giu ten file (bo duong dan trinh duyet co the gui kem), gioi han do dai cot.
    static String cleanFileName(String originalFileName) {
        String name = originalFileName == null ? "" : originalFileName.strip();
        name = name.substring(Math.max(name.lastIndexOf('/'), name.lastIndexOf('\\')) + 1);
        if (name.isEmpty()) {
            throw new InvalidKnowledgeFileException("File name is required");
        }
        if (name.length() > MAX_FILE_NAME_LENGTH) {
            throw new InvalidKnowledgeFileException("File name is too long");
        }
        return name;
    }

    static String extensionOf(String fileName) {
        String lower = fileName.toLowerCase(Locale.ROOT);
        if (lower.endsWith(".pdf")) {
            return ".pdf";
        }
        if (lower.endsWith(".txt")) {
            return ".txt";
        }
        throw new InvalidKnowledgeFileException("Only .pdf and .txt files are supported");
    }

    // Key S3 chi gom ky tu an toan; ten that van luu nguyen o cot file_name.
    static String toKeySegment(String fileName) {
        return fileName.replaceAll("[^A-Za-z0-9._-]", "_");
    }

    private static ExecutorService newIngestionExecutor() {
        AtomicInteger counter = new AtomicInteger();
        return new ThreadPoolExecutor(2, 2, 0, TimeUnit.SECONDS, new ArrayBlockingQueue<>(20), runnable -> {
            Thread thread = new Thread(runnable, "kb-ingest-" + counter.incrementAndGet());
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
