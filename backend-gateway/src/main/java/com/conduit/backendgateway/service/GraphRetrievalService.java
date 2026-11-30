package com.conduit.backendgateway.service;

import com.conduit.backendgateway.repository.KnowledgeBaseRepository.RetrievedChunk;
import java.util.List;
import java.util.UUID;
import org.springframework.stereotype.Service;

/** TASK-78: truy hoi tu do thi tri thuc (Neo4j). Cai dat day du o buoc tiep theo. */
@Service
public class GraphRetrievalService {

    public List<RetrievedChunk> retrieve(UUID agentId, String question, Integer topK) {
        return List.of();
    }
}
