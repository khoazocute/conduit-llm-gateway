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
import com.conduit.backendgateway.repository.KnowledgeBaseRepository;
import com.conduit.backendgateway.repository.KnowledgeBaseRepository.ChunkMetadata;
import com.conduit.backendgateway.repository.KnowledgeBaseRepository.RetrievedChunk;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.HashMap;
import java.util.Map;
import java.util.Objects;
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

    private static final ObjectMapper JSON = new ObjectMapper();

    private final AgentRepository agentRepository;
    private final RagPipeline ragPipeline;
    private final KnowledgeBaseRepository knowledgeBaseRepository;

    public RagRetrievalTestService(AgentRepository agentRepository, RagPipeline ragPipeline,
            KnowledgeBaseRepository knowledgeBaseRepository) {
        this.agentRepository = agentRepository;
        this.ragPipeline = ragPipeline;
        this.knowledgeBaseRepository = knowledgeBaseRepository;
    }

    public RetrievalTestResponse test(UUID agentId, UserPrincipal principal, RetrievalTestRequest request) {
        Agent agent = findAuthorized(agentId, principal);
        RagConfig config = agent.getRagConfig();
        List<RetrievedChunk> chunks = ragPipeline.retrieveOnly(agentId, config, request.question(), request.topK());
        KbType kbType = config == null ? KbType.vector : config.kbType();
        // Giong RagPipeline.retrieve: top_k cua buoc retrieve > top_k cua agent; context_chars thang top_k, tru khi
        // nguoi thu ghi de top_k (khi do backend bo context_chars).
        Map<String, Object> retrieveParams = retrieveParams(config);
        Integer contextChars = request.topK() == null ? asInt(retrieveParams.get("context_chars")) : null;
        Integer topK = request.topK() != null ? request.topK()
                : contextChars != null ? null
                : asInt(retrieveParams.get("top_k")) != null ? asInt(retrieveParams.get("top_k"))
                : config != null ? config.topK() : Integer.valueOf(chunks.size());

        Map<String, ChunkMetadata> metadata = metadataOf(agentId, chunks);
        List<RetrievalTestResponse.Hit> hits = new java.util.ArrayList<>();
        for (int i = 0; i < chunks.size(); i++) {
            RetrievedChunk c = chunks.get(i);
            ChunkMetadata m = metadata.get(key(c.getSourceFile(), c.getChunkIndex(), md5(c.getChunkText())));
            hits.add(new RetrievalTestResponse.Hit(i + 1, c.getSourceFile(), c.getChunkIndex(), c.getDistance(),
                    c.getChunkText(), m == null ? null : m.getContextPrefix(),
                    m == null ? null : headingPath(m.getHeadingPath()),
                    m == null ? null : m.getStartChar(), m == null ? null : m.getEndChar()));
        }
        String distanceKind = switch (kbType) {
            case vector -> "cosine";
            case graph -> "graph";
            case hybrid -> "rrf";
        };
        return new RetrievalTestResponse(kbType.name(), topK, contextChars, distanceKind, hits);
    }

    private static Map<String, Object> retrieveParams(RagConfig config) {
        if (config == null || config.pipeline() == null) {
            return Map.of();
        }
        return config.pipeline().stream()
                .filter(s -> s.step().equals("retrieve") && s.params() != null)
                .findFirst()
                .map(RagConfig.PipelineStep::params)
                .orElse(Map.of());
    }

    private static Integer asInt(Object value) {
        return value instanceof Integer i ? i : null;
    }

    // Mot truy van cho ca danh sach (toi da 20 doan). Doan do thi (khong nam trong kb_chunks) -> khong co metadata.
    private Map<String, ChunkMetadata> metadataOf(UUID agentId, List<RetrievedChunk> chunks) {
        List<Integer> indexes = chunks.stream().map(RetrievedChunk::getChunkIndex).filter(Objects::nonNull)
                .distinct().toList();
        List<String> files = chunks.stream().map(RetrievedChunk::getSourceFile).filter(Objects::nonNull)
                .distinct().toList();
        if (indexes.isEmpty() || files.isEmpty()) {
            return Map.of();
        }
        Map<String, ChunkMetadata> out = new HashMap<>();
        for (ChunkMetadata m : knowledgeBaseRepository.findChunkMetadata(agentId, indexes, files)) {
            out.putIfAbsent(key(m.getSourceFile(), m.getChunkIndex(), m.getTextHash()), m);
        }
        return out;
    }

    private static String key(String file, Integer index, String textHash) {
        return file + "#" + index + "#" + textHash;
    }

    static String md5(String text) {
        if (text == null) {
            return null;
        }
        try {
            return HexFormat.of().formatHex(
                    MessageDigest.getInstance("MD5").digest(text.getBytes(StandardCharsets.UTF_8)));
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }

    private static List<String> headingPath(String json) {
        if (json == null) {
            return null;
        }
        try {
            return JSON.readValue(json, new TypeReference<List<String>>() { });
        } catch (Exception e) {
            return null;
        }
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
