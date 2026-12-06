package com.conduit.backendgateway.service;

import com.conduit.backendgateway.domain.Agent;
import com.conduit.backendgateway.domain.enums.UserRole;
import com.conduit.backendgateway.domain.rag.KbType;
import com.conduit.backendgateway.domain.rag.RagConfig;
import com.conduit.backendgateway.dto.agent.RetrievalTestRequest;
import com.conduit.backendgateway.dto.agent.RetrievalTestResponse;
import com.conduit.backendgateway.exception.ForbiddenActionException;
import com.conduit.backendgateway.exception.ResourceNotFoundException;
import com.conduit.backendgateway.repository.AgentRepository;
import com.conduit.backendgateway.repository.KnowledgeBaseRepository.RetrievedChunk;
import com.conduit.backendgateway.security.UserPrincipal;
import java.util.List;
import java.util.UUID;
import org.springframework.stereotype.Service;

/**
 * Thử truy hồi (học từ Dify): creator xem đoạn nào được lấy cho một câu hỏi, theo ĐÚNG cấu hình RAG của agent
 * (vector hoặc graph). Chỉ bước truy hồi: không phân tích câu hỏi bằng LLM, không gọi LLM trả lời, không trừ
 * credit, không lưu tin nhắn. ABAC giống cấu hình RAG: chỉ chủ agent hoặc admin, ở mọi trạng thái agent.
 * Nội dung đoạn trả về là tài liệu CỦA agent đó (truy hồi luôn lọc theo agent_id), nên không lộ tài liệu agent khác.
 */
@Service
public class RagRetrievalTestService {

    private final AgentRepository agentRepository;
    private final RagPipeline ragPipeline;

    public RagRetrievalTestService(AgentRepository agentRepository, RagPipeline ragPipeline) {
        this.agentRepository = agentRepository;
        this.ragPipeline = ragPipeline;
    }

    public RetrievalTestResponse test(UUID agentId, UserPrincipal principal, RetrievalTestRequest request) {
        Agent agent = findAuthorized(agentId, principal);
        RagConfig config = agent.getRagConfig();
        List<RetrievedChunk> chunks = ragPipeline.retrieveOnly(agentId, config, request.question(), request.topK());
        KbType kbType = config == null ? KbType.vector : config.kbType();
        int topK = request.topK() != null ? request.topK() : config != null ? config.topK() : chunks.size();
        List<RetrievalTestResponse.Hit> hits = chunks.stream()
                .map(c -> new RetrievalTestResponse.Hit(
                        c.getSourceFile(), c.getChunkIndex(), c.getDistance(), c.getChunkText()))
                .toList();
        return new RetrievalTestResponse(kbType.name(), topK, hits);
    }

    private Agent findAuthorized(UUID agentId, UserPrincipal principal) {
        Agent agent = agentRepository.findById(agentId)
                .orElseThrow(() -> new ResourceNotFoundException("Agent not found"));
        boolean allowed = principal != null
                && (principal.getRole() == UserRole.admin || agent.getCreatorId().equals(principal.getId()));
        if (!allowed) {
            throw new ForbiddenActionException("Only the agent owner or an admin can test retrieval");
        }
        return agent;
    }
}
