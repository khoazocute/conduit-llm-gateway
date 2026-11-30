package com.conduit.backendgateway.service;

import com.conduit.backendgateway.rag.AiServiceClient;
import com.conduit.backendgateway.rag.GraphQueryResult;
import com.conduit.backendgateway.repository.KnowledgeBaseRepository.RetrievedChunk;
import java.util.List;
import java.util.UUID;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

/**
 * TASK-78: truy hoi tu do thi tri thuc (Neo4j) qua ai-service. Cung hop dong voi truy hoi vector:
 * danh sach doan (RetrievedChunk), rong khi khong co gi hoac loi (chat van chay, chi khong co ngu canh).
 * agentId la agent cua hoi thoai (lay phia server), khong bao gio tu noi dung nguoi dung.
 */
@Service
public class GraphRetrievalService {

    private static final Logger log = LoggerFactory.getLogger(GraphRetrievalService.class);

    private final AiServiceClient aiServiceClient;
    private final int defaultTopK;

    public GraphRetrievalService(AiServiceClient aiServiceClient, @Value("${app.rag.top-k:4}") int defaultTopK) {
        this.aiServiceClient = aiServiceClient;
        this.defaultTopK = defaultTopK;
    }

    public List<RetrievedChunk> retrieve(UUID agentId, String question, Integer topK) {
        int k = topK != null ? topK : defaultTopK;
        if (agentId == null || question == null || question.isBlank() || k <= 0) {
            return List.of();
        }
        try {
            GraphQueryResult result = aiServiceClient.graphQuery(agentId, question, k);
            if (result == null || result.chunks() == null) {
                return List.of();
            }
            List<RetrievedChunk> chunks = result.chunks().stream()
                    .filter(c -> c.chunkText() != null && !c.chunkText().isBlank())
                    .map(c -> (RetrievedChunk) c)
                    .limit(k)
                    .toList();
            log.info("Graph retrieval: agent={} chunks={}", agentId, chunks.size());
            return chunks;
        } catch (RuntimeException e) {
            log.warn("Graph retrieval failed, answering without reference context: agent={}", agentId, e);
            return List.of();
        }
    }
}
