package com.conduit.backendgateway.service;

import com.conduit.backendgateway.domain.rag.KbType;
import com.conduit.backendgateway.domain.rag.RagConfig;
import com.conduit.backendgateway.rag.AiServiceClient;
import com.conduit.backendgateway.rag.QueryRewrite;
import com.conduit.backendgateway.rag.RrfFusion;
import com.conduit.backendgateway.rag.ReferenceContext;
import com.conduit.backendgateway.repository.KnowledgeBaseRepository.RetrievedChunk;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

/**
 * TASK-80 (D21 (c)): pipeline RAG tuyen tinh, cau hinh theo agent (agents.rag_config.pipeline).
 * Cac buoc theo thu tu co dinh, buoc tat thi bo qua:
 *   analyze_query -> retrieve -> build_context -> call_llm
 *
 * - Agent chua co rag_config: hanh vi cu (truy hoi vector, top-k toan cuc, goi LLM).
 * - analyze_query: viet lai cau hoi thanh truy van tim kiem; loi thi dung cau hoi goc. Token chi ghi
 *   log (nhu embedding), khong tru credit cua nguoi dung.
 * - retrieve: vector (pgvector), graph (Neo4j) hoac hybrid (ca hai, gop RRF) theo kb_type; top_k theo cau hinh.
 * - build_context: dung khung "ngu canh tham khao" (ReferenceContext). Tat thi khong chen ngu canh.
 * - call_llm: tat thi ChatService khong goi LLM, chi tra nguon cac doan tim duoc.
 */
@Service
public class RagPipeline {

    private static final Logger log = LoggerFactory.getLogger(RagPipeline.class);

    public record Result(String referenceContext, boolean callLlm, List<RetrievedChunk> chunks) {
        public static Result legacy(String referenceContext) {
            return new Result(referenceContext, true, List.of());
        }
    }

    private final KnowledgeRetrievalService vectorRetrieval;
    private final GraphRetrievalService graphRetrieval;
    private final AiServiceClient aiServiceClient;

    // TASK-77b: bat ban sua (b) (datamarking + nhac lai sau khoi ngu canh). Mac dinh tat = khung goc.
    @Value("${app.rag.hardened-context:false}")
    private boolean hardenedContext;

    // Cat danh sach gop khi agent khong cau hinh top_k (cung gia tri mac dinh voi hai service truy hoi).
    @Value("${app.rag.top-k:4}")
    private int defaultTopK = 4;

    public RagPipeline(
            KnowledgeRetrievalService vectorRetrieval,
            GraphRetrievalService graphRetrieval,
            AiServiceClient aiServiceClient) {
        this.vectorRetrieval = vectorRetrieval;
        this.graphRetrieval = graphRetrieval;
        this.aiServiceClient = aiServiceClient;
    }

    public Result run(UUID agentId, RagConfig config, String question) {
        if (config == null) {
            return Result.legacy(vectorRetrieval.referenceContextFor(agentId, question));
        }
        Map<String, Boolean> enabled = new HashMap<>();
        if (config.pipeline() != null) {
            config.pipeline().forEach(s -> enabled.put(s.step(), s.enabled()));
        }
        boolean analyze = enabled.getOrDefault("analyze_query", false);
        boolean retrieve = enabled.getOrDefault("retrieve", true);
        boolean buildContext = enabled.getOrDefault("build_context", true);
        boolean callLlm = enabled.getOrDefault("call_llm", true);

        String query = question;
        if (analyze) {
            query = analyzeQuery(question);
        }

        List<RetrievedChunk> chunks = List.of();
        if (retrieve) {
            chunks = retrieveByType(agentId, config, query, config.topK());
        }
        String context = buildContext ? ReferenceContext.format(chunks, hardenedContext) : null;
        return new Result(context, callLlm, chunks);
    }

    /**
     * Thử truy hồi cho creator (không LLM, không build_context): chỉ chạy bước retrieve theo kb_type của cấu hình
     * (null = vector như agent chưa có cấu hình). topKOverride null = top_k của cấu hình (hoặc app.rag.top-k).
     */
    public List<RetrievedChunk> retrieveOnly(UUID agentId, RagConfig config, String question, Integer topKOverride) {
        Integer topK = topKOverride != null ? topKOverride : config != null ? config.topK() : null;
        return retrieveByType(agentId, config, question, topK);
    }

    /** Do sau moi danh sach khi gop hybrid: nhu thi nghiem TASK-82 (moi danh sach 20 doan dau). */
    static final int HYBRID_DEPTH = 20;

    private List<RetrievedChunk> retrieveByType(UUID agentId, RagConfig config, String query, Integer topK) {
        KbType type = config == null ? KbType.vector : config.kbType();
        switch (type) {
            case graph:
                return graphRetrieval.retrieve(agentId, query, topK);
            case hybrid:
                // Moi ben loi tra danh sach rong (hanh vi san co cua hai service) nen hybrid tu lui ve ben con lai.
                List<RetrievedChunk> vector = vectorRetrieval.retrieve(agentId, query, HYBRID_DEPTH);
                List<RetrievedChunk> graph = graphRetrieval.retrieve(agentId, query, HYBRID_DEPTH);
                int limit = topK != null ? topK : defaultTopK;
                return RrfFusion.fuse(vector, graph, limit);
            default:
                return vectorRetrieval.retrieve(agentId, query, topK);
        }
    }

    private String analyzeQuery(String question) {
        try {
            QueryRewrite rewrite = aiServiceClient.analyzeQuery(question);
            if (rewrite == null || rewrite.query() == null || rewrite.query().isBlank()) {
                return question;
            }
            // Chi phi buoc nay chi ghi log, khong tru credit (giong embedding cau hoi).
            log.info("RAG analyze_query: model={} prompt_tokens={} completion_tokens={}",
                    rewrite.model(), rewrite.promptTokens(), rewrite.completionTokens());
            return rewrite.query();
        } catch (RuntimeException e) {
            log.warn("RAG analyze_query failed, using the original question", e);
            return question;
        }
    }

    /** Chi cho test (TASK-77b). */
    void setHardenedContext(boolean hardenedContext) {
        this.hardenedContext = hardenedContext;
    }
}
