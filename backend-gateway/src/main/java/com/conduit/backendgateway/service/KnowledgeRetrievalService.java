package com.conduit.backendgateway.service;

import com.conduit.backendgateway.rag.AiServiceClient;
import com.conduit.backendgateway.rag.QueryEmbedding;
import com.conduit.backendgateway.rag.ReferenceContext;
import com.conduit.backendgateway.repository.KnowledgeBaseRepository;
import com.conduit.backendgateway.repository.KnowledgeBaseRepository.RetrievedChunk;
import java.util.List;
import java.util.UUID;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

/**
 * TASK-57b: truy hoi top-k doan cua DUNG agent cua hoi thoai, tra ve khoi "ngu canh tham khao".
 *
 * - Agent khong co tai lieu ready -> tra null, KHONG goi embedding: agent thuong va agent thi
 *   nghiem gui request y het truoc day, khong ton them phi.
 * - Truy hoi loi (ai-service/LiteLLM/DB) -> ghi log, tra null: chat van chay, chi khong co ngu canh.
 */
@Service
public class KnowledgeRetrievalService {

    private static final Logger log = LoggerFactory.getLogger(KnowledgeRetrievalService.class);

    private final KnowledgeBaseRepository knowledgeBaseRepository;
    private final AiServiceClient aiServiceClient;
    private final int topK;

    // TASK-77b: nhu RagPipeline (duong legacy khi agent chua co rag_config).
    @Value("${app.rag.hardened-context:false}")
    private boolean hardenedContext;

    public KnowledgeRetrievalService(
            KnowledgeBaseRepository knowledgeBaseRepository,
            AiServiceClient aiServiceClient,
            @Value("${app.rag.top-k:4}") int topK) {
        this.knowledgeBaseRepository = knowledgeBaseRepository;
        this.aiServiceClient = aiServiceClient;
        this.topK = topK;
    }

    /** Agent co tai lieu san sang (vector hoac graph) khong; loi DB thi coi nhu khong (chat van chay). */
    public boolean hasDocuments(UUID agentId) {
        try {
            return agentId != null && knowledgeBaseRepository.hasReadyKnowledgeBase(agentId);
        } catch (RuntimeException e) {
            log.warn("RAG hasDocuments failed for agent={}", agentId, e);
            return false;
        }
    }

    public String referenceContextFor(UUID agentId, String question) {
        return ReferenceContext.format(retrieve(agentId, question, null), hardenedContext);
    }

    /** K2a: ung vien hai nhanh cho truy hoi lai, xep hang rieng (chua gop). */
    public record HybridCandidates(List<RetrievedChunk> vector, List<RetrievedChunk> bm25) {
        static final HybridCandidates EMPTY = new HybridCandidates(List.of(), List.of());
    }

    /**
     * K2a: {@code depth} doan dau cua nhanh vector va cua nhanh BM25, embedding cau hoi MOT lan (dung cho ca khoang cach
     * cosine cua doan chi khop tu khoa). Loi thi tra rong nhu {@link #retrieve}.
     */
    public HybridCandidates retrieveHybrid(UUID agentId, String question, int depth) {
        return retrieveHybrid(agentId, question, depth, false);
    }

    // K2b: withContext = BM25 tim tren tien to metadata + noi dung (retrieve.params.bm25_metadata). Vector khong doi.
    public HybridCandidates retrieveHybrid(UUID agentId, String question, int depth, boolean withContext) {
        if (agentId == null || question == null || question.isBlank() || depth <= 0) {
            return HybridCandidates.EMPTY;
        }
        try {
            if (!knowledgeBaseRepository.hasReadyChunks(agentId)) {
                return HybridCandidates.EMPTY;
            }
            QueryEmbedding query = aiServiceClient.embedQuery(question);
            if (query == null || query.embedding() == null
                    || query.embedding().size() != KnowledgeBaseIngestionService.EMBEDDING_DIMENSIONS) {
                throw new IllegalStateException("ai-service returned an invalid query embedding");
            }
            String vector = KnowledgeBaseIngestionService.toVectorLiteral(query.embedding());
            List<RetrievedChunk> dense = knowledgeBaseRepository.findNearestChunks(agentId, vector, depth);
            List<RetrievedChunk> bm25 = List.copyOf(knowledgeBaseRepository.findBm25Chunks(agentId, question, vector, depth,
                    withContext));
            log.info("RAG hybrid retrieval: agent={} vector={} bm25={} bm25_metadata={} model={} prompt_tokens={}",
                    agentId, dense.size(), bm25.size(), withContext, query.model(), query.promptTokens());
            return new HybridCandidates(dense, bm25);
        } catch (RuntimeException e) {
            log.warn("RAG hybrid retrieval failed, answering without reference context: agent={}", agentId, e);
            return HybridCandidates.EMPTY;
        }
    }

    // TASK-80: truy hoi top-k doan (topKOverride = rag_config.top_k cua agent, null -> app.rag.top-k).
    // Rong khi khong co tai lieu san sang hoac truy hoi loi; chat van chay, chi khong co ngu canh.
    public List<RetrievedChunk> retrieve(UUID agentId, String question, Integer topKOverride) {
        int k = topKOverride != null ? topKOverride : topK;
        if (agentId == null || question == null || question.isBlank() || k <= 0) {
            return List.of();
        }
        try {
            if (!knowledgeBaseRepository.hasReadyChunks(agentId)) {
                return List.of();
            }
            QueryEmbedding query = aiServiceClient.embedQuery(question);
            if (query == null || query.embedding() == null
                    || query.embedding().size() != KnowledgeBaseIngestionService.EMBEDDING_DIMENSIONS) {
                throw new IllegalStateException("ai-service returned an invalid query embedding");
            }
            List<RetrievedChunk> chunks = knowledgeBaseRepository.findNearestChunks(
                    agentId, KnowledgeBaseIngestionService.toVectorLiteral(query.embedding()), k);
            // Chi phi embedding cau hoi hien chi ghi log (giong luc nap tai lieu) - xem log-khoa.
            log.info("RAG retrieval: agent={} chunks={} model={} prompt_tokens={} distances={}",
                    agentId, chunks.size(), query.model(), query.promptTokens(),
                    chunks.stream().map(RetrievedChunk::getDistance).toList());
            return chunks;
        } catch (RuntimeException e) {
            log.warn("RAG retrieval failed, answering without reference context: agent={}", agentId, e);
            return List.of();
        }
    }
}
