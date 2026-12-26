package com.conduit.backendgateway.service;

import com.conduit.backendgateway.domain.Agent;
import com.conduit.backendgateway.domain.enums.UserRole;
import com.conduit.backendgateway.domain.rag.KbType;
import com.conduit.backendgateway.domain.rag.RagConfig;
import com.conduit.backendgateway.rag.ChunkingParams;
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

    /** Kiem gia tri va dua ve dang chuan: pipeline du cac module, giu thu tu creator chon. */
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

        List<RagConfig.PipelineStep> pipeline = normalizePipeline(request.pipeline());
        // K2a: BM25 tinh tren bang kb_chunks (kho vector). Kho graph khong co doan trong kb_chunks; kho "hybrid" da la
        // vector + graph (RRF) - chua ho tro gop ba nhanh, bao loi thay vi am tham bo qua.
        boolean bm25 = pipeline.stream().anyMatch(s -> s.step().equals("retrieve") && s.enabled()
                && s.params() != null && Boolean.TRUE.equals(s.params().get("bm25")));
        if (bm25 && kbType != KbType.vector) {
            throw new InvalidRagConfigException("pipeline step retrieve param bm25 requires kb_type vector");
        }
        boolean bm25Metadata = pipeline.stream().anyMatch(s -> s.step().equals("retrieve") && s.enabled()
                && s.params() != null && Boolean.TRUE.equals(s.params().get("bm25_metadata")));
        if (bm25Metadata && !bm25) {
            throw new InvalidRagConfigException("pipeline step retrieve param bm25_metadata requires bm25 true");
        }
        // K2b: kho graph khong embedding doan qua kb_chunks -> tien to metadata khong co tac dung.
        if (Boolean.TRUE.equals(params.get(ChunkingParams.METADATA_PREFIX)) && kbType == KbType.graph) {
            throw new InvalidRagConfigException("chunking.params.metadata_prefix requires kb_type vector or hybrid");
        }
        return new RagConfig(kbType, new RagConfig.Chunking(method, params), topK, pipeline);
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
        Object metadataPrefix = params.get(ChunkingParams.METADATA_PREFIX);
        if (metadataPrefix != null && !(metadataPrefix instanceof Boolean)) {
            throw new InvalidRagConfigException("chunking.params.metadata_prefix must be a boolean");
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

    /**
     * D21 (c): giu NGUYEN thu tu creator gui, kiem tung module (ten, tham so) va luat thu tu tren cac buoc dang bat.
     * Module thieu duoc chen vao vi tri chuan (truoc module chuan ke tiep dang co trong danh sach), mac dinh theo
     * RagConfigOptions.PIPELINE_DEFAULTS; cau hinh 4 buoc cu van hop le. Ten cu analyze_query duoc doi thanh rewrite_query.
     */
    static List<RagConfig.PipelineStep> normalizePipeline(List<RagConfigRequest.PipelineStep> raw) {
        List<RagConfig.PipelineStep> steps = new ArrayList<>();
        Set<String> seen = new HashSet<>();
        if (raw != null) {
            for (RagConfigRequest.PipelineStep in : raw) {
                String name = RagConfigOptions.STEP_ALIASES.getOrDefault(in.step(), in.step());
                if (!RagConfigOptions.PIPELINE_STEPS.contains(name)) {
                    throw new InvalidRagConfigException(
                            "pipeline step must be one of " + RagConfigOptions.PIPELINE_STEPS);
                }
                if (!seen.add(name)) {
                    throw new InvalidRagConfigException("pipeline step is duplicated: " + name);
                }
                steps.add(new RagConfig.PipelineStep(name, in.enabled(), normalizeStepParams(name, in.params())));
            }
        }
        insertMissing(steps);
        checkOrder(steps);
        return steps;
    }

    /** Chen module chuan con thieu (mac dinh) vao vi tri chuan; dung chung voi RagPipeline cho cau hinh luu tu truoc. */
    static void insertMissing(List<RagConfig.PipelineStep> steps) {
        List<String> canonical = RagConfigOptions.PIPELINE_STEPS;
        for (int i = 0; i < canonical.size(); i++) {
            String name = canonical.get(i);
            if (steps.stream().anyMatch(s -> s.step().equals(name))) {
                continue;
            }
            // Ngay SAU module dung truoc no trong thu tu chuan (vd. filter_relevance ngay sau retrieve), du creator
            // xep lai the nao; khong co module nao dung truoc thi dat dau danh sach.
            int at = 0;
            for (int k = 0; k < steps.size(); k++) {
                if (canonical.indexOf(steps.get(k).step()) < i) {
                    at = k + 1;
                }
            }
            boolean on = RagConfigOptions.PIPELINE_DEFAULTS.get(name);
            if (name.equals("filter_relevance")) {
                // Chi bat mac dinh khi co retrieve dang bat (luat "filter_relevance needs retrieve").
                on = on && steps.stream().anyMatch(s -> s.step().equals("retrieve") && s.enabled());
            }
            if (name.equals("web_search")) {
                // Chi de nghi tim web khi co buoc ket luan "tai lieu khong co thong tin".
                on = on && steps.stream().anyMatch(s -> s.step().equals("filter_relevance") && s.enabled());
            }
            steps.add(at, new RagConfig.PipelineStep(name, on, Map.of()));
        }
    }

    private static Map<String, Object> normalizeStepParams(String step, Map<String, Object> raw) {
        Map<String, RagConfigOptions.ParamSpec> specs = RagConfigOptions.STEP_PARAMS.getOrDefault(step, Map.of());
        Map<String, Object> out = new LinkedHashMap<>();
        if (raw == null) {
            return out;
        }
        for (Map.Entry<String, Object> e : raw.entrySet()) {
            String key = e.getKey();
            RagConfigOptions.ParamSpec spec = specs.get(key);
            if (spec == null) {
                throw new InvalidRagConfigException("pipeline step " + step + " does not accept param '" + key
                        + "', allowed: " + specs.keySet().stream().sorted().toList());
            }
            Object value = e.getValue();
            if (value == null) {
                continue; // null = khong dat
            }
            String where = "pipeline step " + step + " param " + key;
            switch (spec.type()) {
                case BOOLEAN -> {
                    if (!(value instanceof Boolean)) {
                        throw new InvalidRagConfigException(where + " must be true or false");
                    }
                }
                case INT -> {
                    if (!(value instanceof Integer i) || i < spec.min() || i > spec.max()) {
                        throw new InvalidRagConfigException(where + " must be an integer between "
                                + (int) spec.min() + " and " + (int) spec.max());
                    }
                }
                case NUMBER -> {
                    if (!(value instanceof Number n) || n.doubleValue() < spec.min() || n.doubleValue() > spec.max()) {
                        throw new InvalidRagConfigException(where + " must be a number between "
                                + spec.min() + " and " + spec.max());
                    }
                }
                default -> throw new IllegalStateException();
            }
            out.put(key, value);
        }
        return out;
    }

    /** Luat thu tu (chi tinh cac buoc dang bat, tru call_llm phai la phan tu cuoi cua danh sach). */
    private static void checkOrder(List<RagConfig.PipelineStep> steps) {
        Map<String, Integer> pos = new LinkedHashMap<>();
        Map<String, Boolean> on = new LinkedHashMap<>();
        for (int i = 0; i < steps.size(); i++) {
            pos.put(steps.get(i).step(), i);
            on.put(steps.get(i).step(), steps.get(i).enabled());
        }
        if (pos.get("call_llm") != steps.size() - 1) {
            throw new InvalidRagConfigException("pipeline step call_llm must be the last step");
        }
        boolean retrieve = on.get("retrieve");
        boolean recall = on.get("recall_memory");
        if (on.get("filter_relevance") && !retrieve) {
            throw new InvalidRagConfigException("pipeline step filter_relevance needs retrieve to be enabled");
        }
        if (on.get("web_search") && !on.get("filter_relevance")) {
            throw new InvalidRagConfigException("pipeline step web_search needs filter_relevance to be enabled");
        }
        mustPrecede(on, pos, "filter_relevance", "web_search");
        if (on.get("build_context") && !retrieve && !recall) {
            throw new InvalidRagConfigException(
                    "pipeline step build_context needs retrieve or recall_memory to be enabled");
        }
        if (retrieve) {
            mustPrecede(on, pos, "detect_language", "retrieve");
            mustPrecede(on, pos, "rewrite_query", "retrieve");
            mustPrecede(on, pos, "retrieve", "filter_relevance");
        }
        mustPrecede(on, pos, "retrieve", "build_context");
        mustPrecede(on, pos, "recall_memory", "build_context");
        if (on.get("filter_relevance")) {
            mustPrecede(on, pos, "filter_relevance", "build_context");
        }
    }

    /** Neu ca hai buoc dang bat thi {@code before} phai dung truoc {@code after}. */
    private static void mustPrecede(Map<String, Boolean> on, Map<String, Integer> pos, String before, String after) {
        if (on.get(before) && on.get(after) && pos.get(before) > pos.get(after)) {
            throw new InvalidRagConfigException("pipeline step " + before + " must come before " + after);
        }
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
