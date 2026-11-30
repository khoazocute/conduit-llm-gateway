package com.conduit.backendgateway.service;

import com.conduit.backendgateway.domain.Agent;
import com.conduit.backendgateway.domain.enums.UserRole;
import com.conduit.backendgateway.domain.rag.KbType;
import com.conduit.backendgateway.domain.rag.RagConfig;
import com.conduit.backendgateway.domain.rag.RagConfigOptions;
import com.conduit.backendgateway.dto.agent.RagConfigRequest;
import com.conduit.backendgateway.dto.agent.RagConfigResponse;
import com.conduit.backendgateway.exception.ForbiddenActionException;
import com.conduit.backendgateway.exception.InvalidRagConfigException;
import com.conduit.backendgateway.exception.ResourceNotFoundException;
import com.conduit.backendgateway.repository.AgentRepository;
import com.conduit.backendgateway.security.UserPrincipal;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * TASK-79: doc/ghi cau hinh RAG cua agent (D21, dong gop 2).
 * ABAC: chi chu agent hoac admin, o MOI trang thai agent (doi cau hinh agent da publish van duoc;
 * nap lai tai lieu theo cau hinh moi la viec cua duong nap). Tach khoi AgentService vi PATCH
 * /agents/{id} chi cho chu agent va chi o draft/rejected.
 */
@Service
public class AgentRagConfigService {

    private final AgentRepository agentRepository;
    private final String indexMethod;

    public AgentRagConfigService(
            AgentRepository agentRepository,
            // Cap he thong; doi khi chot ket qua danh gia index (TASK-75/76).
            @Value("${app.rag.index-method:none}") String indexMethod) {
        this.agentRepository = agentRepository;
        this.indexMethod = indexMethod;
    }

    public RagConfigResponse get(UUID agentId, UserPrincipal principal) {
        Agent agent = findAuthorized(agentId, principal);
        return new RagConfigResponse(agent.getId(), agent.getRagConfig(), indexMethod);
    }

    @Transactional
    public RagConfigResponse put(UUID agentId, UserPrincipal principal, RagConfigRequest request) {
        Agent agent = findAuthorized(agentId, principal);
        agent.setRagConfig(normalize(request));
        Agent saved = agentRepository.saveAndFlush(agent);
        return new RagConfigResponse(saved.getId(), saved.getRagConfig(), indexMethod);
    }

    @Transactional
    public void delete(UUID agentId, UserPrincipal principal) {
        Agent agent = findAuthorized(agentId, principal);
        agent.setRagConfig(null);
        agentRepository.saveAndFlush(agent);
    }

    /** Kiem gia tri va dua ve dang chuan: pipeline du 4 buoc theo thu tu co dinh. */
    static RagConfig normalize(RagConfigRequest request) {
        KbType kbType = Arrays.stream(KbType.values())
                .filter(t -> t.name().equals(request.kbType()))
                .findFirst()
                .orElseThrow(() -> new InvalidRagConfigException(
                        "kb_type must be one of " + Arrays.toString(KbType.values())));

        String method = request.chunking().method();
        if (!RagConfigOptions.CHUNKING_METHODS.contains(method)) {
            throw new InvalidRagConfigException("chunking.method must be one of "
                    + RagConfigOptions.CHUNKING_METHODS.stream().sorted().toList());
        }
        Map<String, Object> params = normalizeParams(method, request.chunking().params());

        int topK = request.topK() == null ? RagConfigOptions.TOP_K_DEFAULT : request.topK();
        if (topK < RagConfigOptions.TOP_K_MIN || topK > RagConfigOptions.TOP_K_MAX) {
            throw new InvalidRagConfigException("top_k must be between "
                    + RagConfigOptions.TOP_K_MIN + " and " + RagConfigOptions.TOP_K_MAX);
        }

        return new RagConfig(kbType, new RagConfig.Chunking(method, params), topK,
                normalizePipeline(request.pipeline()));
    }

    private static Map<String, Object> normalizeParams(String method, Map<String, Object> raw) {
        Map<String, Object> params = raw == null ? new LinkedHashMap<>() : new LinkedHashMap<>(raw);
        if (params.size() > RagConfigOptions.MAX_PARAMS) {
            throw new InvalidRagConfigException("chunking.params has too many keys");
        }
        Set<String> allowed = RagConfigOptions.CHUNKING_PARAMS.get(method);
        for (String key : params.keySet()) {
            if (!allowed.contains(key)) {
                throw new InvalidRagConfigException("chunking.params." + key + " is not supported by method '"
                        + method + "', allowed: " + allowed.stream().sorted().toList());
            }
        }
        Integer chunkSize = intParam(params, "chunk_size");
        Integer overlap = intParam(params, "overlap");
        Integer minSize = intParam(params, "min_size");
        Integer buffer = intParam(params, "buffer");
        if (chunkSize != null
                && (chunkSize < RagConfigOptions.CHUNK_SIZE_MIN || chunkSize > RagConfigOptions.CHUNK_SIZE_MAX)) {
            throw new InvalidRagConfigException("chunking.params.chunk_size must be between "
                    + RagConfigOptions.CHUNK_SIZE_MIN + " and " + RagConfigOptions.CHUNK_SIZE_MAX);
        }
        // ai-service (chunking._validate_size_overlap) tu choi overlap >= size/2.
        if (overlap != null && (overlap < 0 || (chunkSize != null && overlap >= chunkSize / 2))) {
            throw new InvalidRagConfigException(
                    "chunking.params.overlap must be >= 0 and smaller than half of chunk_size");
        }
        if (minSize != null && (minSize < 0 || (chunkSize != null && minSize > chunkSize))) {
            throw new InvalidRagConfigException(
                    "chunking.params.min_size must be >= 0 and not larger than chunk_size");
        }
        if (buffer != null && (buffer < 0 || buffer > 5)) {
            throw new InvalidRagConfigException("chunking.params.buffer must be between 0 and 5");
        }
        Object percentile = params.get("breakpoint_percentile");
        if (percentile != null && !(percentile instanceof Number n && n.doubleValue() > 0 && n.doubleValue() < 100)) {
            throw new InvalidRagConfigException("chunking.params.breakpoint_percentile must be a number in (0, 100)");
        }
        return params;
    }

    private static Integer intParam(Map<String, Object> params, String key) {
        Object value = params.get(key);
        if (value == null) {
            return null;
        }
        if (value instanceof Integer i) {
            return i;
        }
        throw new InvalidRagConfigException("chunking.params." + key + " must be an integer");
    }

    private static List<RagConfig.PipelineStep> normalizePipeline(List<RagConfigRequest.PipelineStep> raw) {
        Map<String, Boolean> enabled = new LinkedHashMap<>(RagConfigOptions.PIPELINE_DEFAULTS);
        if (raw != null) {
            Set<String> seen = new HashSet<>();
            for (RagConfigRequest.PipelineStep step : raw) {
                if (!RagConfigOptions.PIPELINE_STEPS.contains(step.step())) {
                    throw new InvalidRagConfigException(
                            "pipeline step must be one of " + RagConfigOptions.PIPELINE_STEPS);
                }
                if (!seen.add(step.step())) {
                    throw new InvalidRagConfigException("pipeline step is duplicated: " + step.step());
                }
                enabled.put(step.step(), step.enabled());
            }
        }
        if (enabled.get("build_context") && !enabled.get("retrieve")) {
            throw new InvalidRagConfigException("pipeline step build_context needs retrieve to be enabled");
        }
        List<RagConfig.PipelineStep> pipeline = new ArrayList<>();
        for (String step : RagConfigOptions.PIPELINE_STEPS) {
            pipeline.add(new RagConfig.PipelineStep(step, enabled.get(step)));
        }
        return pipeline;
    }

    private Agent findAuthorized(UUID agentId, UserPrincipal principal) {
        Agent agent = agentRepository.findById(agentId)
                .orElseThrow(() -> new ResourceNotFoundException("Agent not found"));
        boolean allowed = principal != null
                && (principal.getRole() == UserRole.admin || agent.getCreatorId().equals(principal.getId()));
        if (!allowed) {
            throw new ForbiddenActionException("Only the agent owner or an admin can access its RAG config");
        }
        return agent;
    }
}
