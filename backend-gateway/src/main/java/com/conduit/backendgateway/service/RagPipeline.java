package com.conduit.backendgateway.service;

import com.conduit.backendgateway.adapter.ChatTurn;
import com.conduit.backendgateway.domain.rag.KbType;
import com.conduit.backendgateway.domain.rag.RagConfig;
import com.conduit.backendgateway.domain.rag.RagConfigOptions;
import com.conduit.backendgateway.rag.AiServiceClient;
import com.conduit.backendgateway.rag.PipelineState;
import com.conduit.backendgateway.rag.PipelineStepHandler;
import com.conduit.backendgateway.rag.QueryRewrite;
import com.conduit.backendgateway.rag.ReferenceContext;
import com.conduit.backendgateway.rag.RetrievalSource;
import com.conduit.backendgateway.rag.RrfFusion;
import com.conduit.backendgateway.repository.KnowledgeBaseRepository.RetrievedChunk;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.regex.Pattern;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

/**
 * D21 (c): pipeline RAG cau hinh theo agent (agents.rag_config.pipeline), chay theo DUNG thu tu creator xep.
 * Moi module la mot {@link PipelineStepHandler}; module tat thi bo qua. Module co san:
 * <ul>
 *   <li>detect_language: doan ngon ngu cau hoi (heuristic, khong goi LLM), them cau "tra loi bang tieng X" vao prompt.</li>
 *   <li>rewrite_query (ten cu analyze_query): viet lai cau hoi thanh truy van tim kiem; loi thi dung cau hoi goc.
 *       Token chi ghi log (nhu embedding), khong tru credit.</li>
 *   <li>retrieve: gop cac {@link RetrievalSource} (kho cua agent: vector/graph/hybrid theo kb_type); {@code top_k}
 *       hoac {@code context_chars} (lay doan theo ngan sach ky tu, quy tac TASK-76b).</li>
 *   <li>filter_relevance: bo doan co khoang cach &gt; {@code max_distance}.</li>
 *   <li>build_context: khung "ngu canh tham khao" (ReferenceContext). Khong co doan nao thi khong chen ngu canh.</li>
 *   <li>call_llm: tat thi ChatService khong goi LLM, chi tra nguon cac doan tim duoc.</li>
 * </ul>
 * Module moi (vd. recall_memory) them bang bean {@link PipelineStepHandler}; nguon truy hoi moi bang bean
 * {@link RetrievalSource}. Agent chua co rag_config: hanh vi cu (truy hoi vector, top-k toan cuc, goi LLM).
 */
@Service
public class RagPipeline {

    private static final Logger log = LoggerFactory.getLogger(RagPipeline.class);

    /** Toi da so doan khi lay theo ngan sach ky tu (quy tac TASK-76b). */
    static final int MAX_BUDGET_CHUNKS = 20;

    /**
     * grounded: true = ngu canh co doan lien quan; false = agent co tai lieu nhung khong doan nao du lien quan;
     * null = khong dung RAG hoac khong xac dinh (xem messages.grounded, V8).
     */
    public record Result(String referenceContext, boolean callLlm, List<RetrievedChunk> chunks, String languageHint,
            Boolean grounded, List<RetrievedChunk> nearestLow) {
        public Result(String referenceContext, boolean callLlm, List<RetrievedChunk> chunks) {
            this(referenceContext, callLlm, chunks, null, null, List.of());
        }

        public Result(String referenceContext, boolean callLlm, List<RetrievedChunk> chunks, String languageHint,
                Boolean grounded) {
            this(referenceContext, callLlm, chunks, languageHint, grounded, List.of());
        }

        public static Result legacy(String referenceContext) {
            return new Result(referenceContext, true, List.of(), null, null, List.of());
        }
    }

    private final KnowledgeRetrievalService vectorRetrieval;
    private final GraphRetrievalService graphRetrieval;
    private final AiServiceClient aiServiceClient;
    private final Map<String, PipelineStepHandler> handlers = new LinkedHashMap<>();
    private final List<RetrievalSource> sources = new ArrayList<>();

    // TASK-77b: bat ban sua (b) (datamarking + nhac lai sau khoi ngu canh). Mac dinh tat = khung goc.
    @Value("${app.rag.hardened-context:false}")
    private boolean hardenedContext;

    // Nguong khoang cach mac dinh cua filter_relevance khi creator khong dat max_distance (H2, hieu chinh bang
    // experiments/rag/calibrate_relevance.py). <= 0 = khong loc.
    @Value("${app.rag.relevance.max-distance:0}")
    private double defaultMaxDistance;

    // P0 (12/12): true = nguong chi quyet dinh TU CHOI (cong). Co it nhat mot doan qua nguong thi giu du top-k;
    // false = loc tung doan. Loc tung doan bo mat bang chung o cac doan hang 2-5 (docs/tasks/2026-12-07/log-hung.md).
    @Value("${app.rag.relevance.gate-only:false}")
    private boolean defaultGateOnly;

    // Cat danh sach gop khi agent khong cau hinh top_k (cung gia tri mac dinh voi hai service truy hoi).
    @Value("${app.rag.top-k:4}")
    private int defaultTopK = 4;

    public RagPipeline(
            KnowledgeRetrievalService vectorRetrieval,
            GraphRetrievalService graphRetrieval,
            AiServiceClient aiServiceClient) {
        this(vectorRetrieval, graphRetrieval, aiServiceClient, List.of(), List.of());
    }

    @Autowired
    public RagPipeline(
            KnowledgeRetrievalService vectorRetrieval,
            GraphRetrievalService graphRetrieval,
            AiServiceClient aiServiceClient,
            ObjectProvider<PipelineStepHandler> extraHandlers,
            ObjectProvider<RetrievalSource> extraSources) {
        this(vectorRetrieval, graphRetrieval, aiServiceClient,
                extraHandlers.orderedStream().toList(), extraSources.orderedStream().toList());
    }

    RagPipeline(
            KnowledgeRetrievalService vectorRetrieval,
            GraphRetrievalService graphRetrieval,
            AiServiceClient aiServiceClient,
            List<PipelineStepHandler> extraHandlers,
            List<RetrievalSource> extraSources) {
        this.vectorRetrieval = vectorRetrieval;
        this.graphRetrieval = graphRetrieval;
        this.aiServiceClient = aiServiceClient;
        register("detect_language", (s, p) -> detectLanguage(s));
        register("rewrite_query", this::rewriteQuery);
        register("retrieve", this::retrieve);
        register("filter_relevance", this::filterRelevance);
        register("build_context", (s, p) -> buildContext(s));
        // web_search chi la co (H5): ChatService de nghi tim web khi cau tra loi la cau tu choi.
        register("web_search", (s, p) -> { });
        register("call_llm", (s, p) -> { });
        // Bean ben ngoai THAY module cung ten (vd. rewrite_query co lich su, recall_memory).
        extraHandlers.forEach(h -> handlers.put(h.name(), h));
        sources.add(this::agentKnowledge);
        sources.addAll(extraSources);
    }

    private void register(String name, java.util.function.BiConsumer<PipelineState, Map<String, Object>> body) {
        handlers.put(name, new PipelineStepHandler() {
            @Override
            public String name() {
                return name;
            }

            @Override
            public void apply(PipelineState state, Map<String, Object> params) {
                body.accept(state, params);
            }
        });
    }

    public Result run(UUID agentId, RagConfig config, String question) {
        return run(agentId, config, question, List.of());
    }

    /** {@code history}: cac luot TRUOC cau hoi hien tai (khong gom cau hoi nay); module co the dung de viet lai cau hoi. */
    public Result run(UUID agentId, RagConfig config, String question, List<ChatTurn> history) {
        return run(agentId, config, question, history, null, null);
    }

    /**
     * Luong chat (K1-K3): {@code userId}/{@code conversationId} lay tu hoi thoai DA kiem chu so huu o ChatService;
     * cac nguon/module can tenant (file dinh kem, bo nho) doc tu day. Agent chua co rag_config: van hanh vi cu, TRU khi
     * hoi thoai co tai lieu tu nguon khac (vd. file nguoi dung dinh kem) - khi do chay pipeline mac dinh (vector) de
     * nguon do duoc truy hoi.
     */
    public Result run(UUID agentId, RagConfig config, String question, List<ChatTurn> history,
            UUID userId, UUID conversationId) {
        if (config == null) {
            PipelineState probe = new PipelineState(agentId, DEFAULT_CONFIG, question, history, userId, conversationId);
            if (!hasExtraContent(probe)) {
                return Result.legacy(vectorRetrieval.referenceContextFor(agentId, question));
            }
            config = DEFAULT_CONFIG;
        }
        PipelineState state = new PipelineState(agentId, config, question, history, userId, conversationId);
        state.setCallLlm(stepEnabled(config, "call_llm", true));
        execute(state, config, null, false);
        return new Result(state.referenceContext(), state.callLlm(), state.chunks(), state.languageHint(),
                state.grounded(), state.filteredOut());
    }

    /**
     * Thu truy hoi cho creator: chay pipeline cua agent toi TRUOC build_context (khong goi LLM tra loi, khong dung
     * ngu canh). Cac module dang bat (rewrite_query, filter_relevance...) chay that nen thay dung nhung gi chat se thay.
     * Cau hinh null = vector nhu agent chua co cau hinh. topKOverride null = top_k cua cau hinh.
     */
    public List<RetrievedChunk> retrieveOnly(UUID agentId, RagConfig config, String question, Integer topKOverride) {
        if (config == null) {
            return vectorRetrieval.retrieve(agentId, question, topKOverride);
        }
        PipelineState state = new PipelineState(agentId, config, question, List.of());
        execute(state, config, topKOverride, true);
        return state.chunks();
    }

    private void execute(PipelineState state, RagConfig config, Integer topKOverride, boolean untilContext) {
        for (RagConfig.PipelineStep step : effectivePipeline(config)) {
            String name = RagConfigOptions.STEP_ALIASES.getOrDefault(step.step(), step.step());
            if (!step.enabled()) {
                continue;
            }
            if (untilContext && (name.equals("build_context") || name.equals("call_llm"))) {
                continue;
            }
            PipelineStepHandler handler = handlers.get(name);
            if (handler == null) {
                log.debug("RAG pipeline: no handler for step {}, skipped", name);
                continue;
            }
            Map<String, Object> params = step.params() == null ? new HashMap<>() : new HashMap<>(step.params());
            if (name.equals("retrieve") && topKOverride != null) {
                params.put("top_k", topKOverride);
                params.remove("context_chars");
            }
            try {
                handler.apply(state, params);
            } catch (RuntimeException e) {
                log.warn("RAG pipeline step {} failed, continuing", name, e);
            }
        }
    }

    /**
     * Pipeline luu o dong cu co the thieu module (hoac dung ten analyze_query): doi ten cu, chen module thieu o vi
     * tri chuan voi gia tri mac dinh. Khong co danh sach thi dung thu tu chuan voi mac dinh.
     */
    private static List<RagConfig.PipelineStep> effectivePipeline(RagConfig config) {
        List<RagConfig.PipelineStep> out = new ArrayList<>();
        if (config.pipeline() != null) {
            for (RagConfig.PipelineStep s : config.pipeline()) {
                out.add(new RagConfig.PipelineStep(
                        RagConfigOptions.STEP_ALIASES.getOrDefault(s.step(), s.step()), s.enabled(), s.params()));
            }
        }
        AgentRagConfigService.insertMissing(out);
        return out;
    }

    /** H5: agent co de nghi "Tim tren web" khong (module web_search, ke ca chen mac dinh cho cau hinh cu). */
    public static boolean webSearchEnabled(RagConfig config) {
        return config != null && stepEnabled(config, "web_search", false);
    }

    private static boolean stepEnabled(RagConfig config, String name, boolean absentDefault) {
        for (RagConfig.PipelineStep s : effectivePipeline(config)) {
            if (RagConfigOptions.STEP_ALIASES.getOrDefault(s.step(), s.step()).equals(name)) {
                return s.enabled();
            }
        }
        return absentDefault;
    }

    // ---- module retrieve -------------------------------------------------------------------------------------

    private void retrieve(PipelineState state, Map<String, Object> params) {
        Integer topKParam = intParam(params, "top_k");
        Integer contextChars = intParam(params, "context_chars");
        RagConfig config = state.config();
        int topK = topKParam != null ? topKParam : config != null && config.topK() != null ? config.topK() : defaultTopK;
        int limit = contextChars != null ? MAX_BUDGET_CHUNKS : topK;
        state.setBm25(Boolean.TRUE.equals(params.get("bm25")));
        state.setBm25Metadata(Boolean.TRUE.equals(params.get("bm25_metadata")));

        List<RetrievedChunk> merged = new ArrayList<>();
        int used = 0;
        for (RetrievalSource source : sources) {
            List<RetrievedChunk> got;
            try {
                got = source.retrieve(state, limit);
            } catch (RuntimeException e) {
                log.warn("RAG retrieval source {} failed, ignored", source.getClass().getSimpleName(), e);
                continue;
            }
            if (got != null && !got.isEmpty()) {
                merged.addAll(got);
                used++;
            }
        }
        if (used > 1) {
            // Nhieu nguon: gop theo khoang cach tang dan (null cuoi), cat theo gioi han.
            merged.sort(Comparator.comparing(RetrievedChunk::getDistance, Comparator.nullsLast(Comparator.naturalOrder())));
        }
        if (merged.size() > limit) {
            merged = new ArrayList<>(merged.subList(0, limit));
        }
        state.setChunks(contextChars != null ? withinBudget(merged, contextChars) : merged);
    }

    /** Quy tac TASK-76b: luon lay doan dau, dung khi doan ke tiep lam vuot ngan sach, toi da MAX_BUDGET_CHUNKS doan. */
    static List<RetrievedChunk> withinBudget(List<RetrievedChunk> chunks, int budgetChars) {
        List<RetrievedChunk> out = new ArrayList<>();
        int total = 0;
        for (RetrievedChunk c : chunks) {
            int len = c.getChunkText() == null ? 0 : c.getChunkText().length();
            if (!out.isEmpty() && (total + len > budgetChars || out.size() >= MAX_BUDGET_CHUNKS)) {
                break;
            }
            out.add(c);
            total += len;
        }
        return out;
    }

    /** Nguon dung san: kho tai lieu cua agent theo kb_type (vector, graph, hybrid). */
    private List<RetrievedChunk> agentKnowledge(PipelineState state, int limit) {
        KbType type = state.config() == null ? KbType.vector : state.config().kbType();
        UUID agentId = state.agentId();
        String query = state.query();
        switch (type) {
            case graph:
                return rememberGraph(state, graphRetrieval.retrieve(agentId, query, limit));
            case hybrid:
                // Moi ben loi tra danh sach rong (hanh vi san co cua hai service) nen hybrid tu lui ve ben con lai.
                List<RetrievedChunk> vector = rememberCosine(state, vectorRetrieval.retrieve(agentId, query, HYBRID_DEPTH));
                List<RetrievedChunk> graph = rememberGraph(state, graphRetrieval.retrieve(agentId, query, HYBRID_DEPTH));
                return RrfFusion.fuse(vector, graph, limit);
            default:
                if (state.bm25()) {
                    // K2a: vector + BM25 qua RRF. Doan gop giu cosine that lam distance nen KHONG ghi cosineByKey (khoa
                    // file + so doan co the trung giua hai file cung ten); filter_relevance doc thang distance.
                    KnowledgeRetrievalService.HybridCandidates c = vectorRetrieval.retrieveHybrid(agentId, query, BM25_DEPTH,
                            state.bm25Metadata());
                    return RrfFusion.fuseKeepingDistance(c.vector(), c.bm25(), limit);
                }
                return rememberCosine(state, vectorRetrieval.retrieve(agentId, query, limit));
        }
    }

    /** K2a: do sau moi nhanh khi gop vector + BM25, nhu eval_retrieval_combo.py (DEPTH = 50, RRF k = 60). */
    static final int BM25_DEPTH = 50;

    private static List<RetrievedChunk> rememberCosine(PipelineState state, List<RetrievedChunk> chunks) {
        if (chunks != null) {
            chunks.forEach(c -> state.cosineByKey().putIfAbsent(PipelineState.key(c), c.getDistance()));
        }
        return chunks;
    }

    private static List<RetrievedChunk> rememberGraph(PipelineState state, List<RetrievedChunk> chunks) {
        if (chunks != null) {
            chunks.forEach(c -> state.graphKeys().add(PipelineState.key(c)));
        }
        return chunks;
    }

    /** Do sau moi danh sach khi gop hybrid: nhu thi nghiem TASK-82 (moi danh sach 20 doan dau). */
    static final int HYBRID_DEPTH = 20;

    // ---- module filter_relevance -----------------------------------------------------------------------------

    private void filterRelevance(PipelineState state, Map<String, Object> params) {
        double max = params.get("max_distance") instanceof Number n ? n.doubleValue() : systemMaxDistance(state.config());
        if (max <= 0) {
            return; // khong co nguong (creator khong dat, he thong chua hieu chinh): khong loc
        }
        // Nguong la khoang cach COSINE (hieu chinh o calibrate_relevance.py). Doan graph tim thay (khop thuc the) coi
        // la lien quan; doan cua kho lai dung khoang cach cosine phia vector, khong dung diem RRF sau khi gop.
        List<RetrievedChunk> before = state.chunks();
        List<RetrievedChunk> kept = new ArrayList<>();
        List<RetrievedChunk> dropped = new ArrayList<>();
        for (RetrievedChunk c : before) {
            String key = PipelineState.key(c);
            Double cosine = state.cosineByKey().containsKey(key) ? state.cosineByKey().get(key) : c.getDistance();
            boolean relevant = state.graphKeys().contains(key) || cosine == null || cosine <= max;
            (relevant ? kept : dropped).add(c);
        }
        boolean gateOnly = params.get("gate_only") instanceof Boolean b ? b : defaultGateOnly;
        if (gateOnly && !kept.isEmpty()) {
            kept = new ArrayList<>(before);
            dropped = new ArrayList<>();
        }
        state.setChunks(kept);
        state.setFilteredOut(dropped);
        // "Khong doan nao lien quan" chi khang dinh khi co ung vien bi loai, hoac kho graph tra rong (khong khop thuc
        // the). Vector/lai tra rong khi agent co tai lieu = loi truy hoi, khong phai "tai lieu khong co thong tin".
        KbType type = state.config() == null ? KbType.vector : state.config().kbType();
        state.setRelevanceFiltered(!before.isEmpty() || type == KbType.graph);
    }

    /**
     * Nguong he thong theo cach cat: doan cang ngan thi khoang cach cang nho, nen mot nguong chung se qua long. Cac
     * moc giu ty le loai cau lac chu de >= 97% (distances.csv, relevance-calibration-real-20261209). Voi mac dinh 0,67
     * (TASK-83): doan <= 300 ky tu dung 0,63, con lai 0,67. Cac moc 0,71 va fixed co lon chi co tac dung khi nguoi
     * van hanh dat nguong cao hon. Khong bao gio noi long hon nguong nguoi van hanh dat.
     */
    private double systemMaxDistance(RagConfig config) {
        RagConfig.Chunking chunking = config == null ? null : config.chunking();
        if (defaultMaxDistance <= 0 || chunking == null) {
            return defaultMaxDistance;
        }
        int size = chunking.params() != null && chunking.params().get("chunk_size") instanceof Number n
                ? n.intValue() : 1000;
        if (size <= 300) {
            return Math.min(defaultMaxDistance, 0.63);
        }
        if (size <= 500) {
            return Math.min(defaultMaxDistance, 0.67);
        }
        return chunking.method() == null || chunking.method().equals("fixed")
                ? defaultMaxDistance : Math.min(defaultMaxDistance, 0.71);
    }

    // ---- module build_context --------------------------------------------------------------------------------

    private void buildContext(PipelineState state) {
        buildDocumentContext(state);
        // K2: bo nho dai han (recall_memory) dat TRUOC khoi tai lieu; khong anh huong grounded (chi tinh theo tai lieu).
        String memory = ReferenceContext.memories(state.memories());
        if (memory != null) {
            state.setReferenceContext(state.referenceContext() == null ? memory
                    : memory + "\n\n" + state.referenceContext());
        }
    }

    private void buildDocumentContext(PipelineState state) {
        if (!state.chunks().isEmpty()) {
            state.setReferenceContext(ReferenceContext.format(state.chunks(), hardenedContext));
            state.setGrounded(true);
            return;
        }
        // Rong: neu da loc theo do lien quan va agent thuc su co tai lieu thi day la "tai lieu khong co thong tin",
        // khong phai loi truy hoi -> huong dan mo dau bang NO_DOC_PHRASE roi tra loi bang kien thuc chung co nhan.
        // Chi tinh tai lieu CUA AGENT: file nguoi mua dinh kem khong lam agent "co tai lieu" (NO_DOC_PHRASE noi ve
        // tai lieu cua agent); hoi thoai chi co file ma cau hoi khong lien quan -> tra loi nhu agent khong co tai lieu.
        if (state.relevanceFiltered() && vectorRetrieval.hasDocuments(state.agentId())) {
            state.setReferenceContext(ReferenceContext.noRelevant(state.filteredOut(), hardenedContext));
            state.setGrounded(false);
        }
    }

    /** Agent chua co rag_config ma hoi thoai co tai lieu tu nguon khac: chay pipeline mac dinh, kho vector. */
    static final RagConfig DEFAULT_CONFIG = new RagConfig(KbType.vector, null, null, null);

    /** Mot nguon ngoai kho cua agent (vd. file dinh kem cua hoi thoai) co tai lieu san sang cho luot nay. */
    private boolean hasExtraContent(PipelineState state) {
        for (RetrievalSource source : sources) {
            try {
                if (source.hasContent(state)) {
                    return true;
                }
            } catch (RuntimeException e) {
                log.warn("RAG retrieval source {} hasContent failed, ignored", source.getClass().getSimpleName(), e);
            }
        }
        return false;
    }

    // ---- module rewrite_query --------------------------------------------------------------------------------

    /** Mac dinh history_turns khi creator bat use_history ma khong dat so luot (K1). */
    static final int DEFAULT_HISTORY_TURNS = 4;

    private void rewriteQuery(PipelineState state, Map<String, Object> params) {
        String question = state.question();
        // K1: use_history = gui kem history_turns luot TRUOC cau hoi de viet lai cau hoi noi tiep ("con cai kia?").
        boolean useHistory = Boolean.TRUE.equals(params.get("use_history"));
        Integer turnsParam = intParam(params, "history_turns");
        int turns = turnsParam != null ? turnsParam : DEFAULT_HISTORY_TURNS;
        List<ChatTurn> history = state.history();
        List<ChatTurn> recent = !useHistory || history.isEmpty() || turns <= 0
                ? List.of()
                : history.subList(Math.max(0, history.size() - turns), history.size());
        try {
            QueryRewrite rewrite = recent.isEmpty()
                    ? aiServiceClient.analyzeQuery(question)
                    : aiServiceClient.analyzeQuery(question, recent);
            if (rewrite == null || rewrite.query() == null || rewrite.query().isBlank()) {
                return;
            }
            // Chi phi buoc nay chi ghi log, khong tru credit (giong embedding cau hoi).
            log.info("RAG rewrite_query: model={} prompt_tokens={} completion_tokens={}",
                    rewrite.model(), rewrite.promptTokens(), rewrite.completionTokens());
            state.setQuery(rewrite.query());
        } catch (RuntimeException e) {
            log.warn("RAG rewrite_query failed, using the original question", e);
        }
    }

    // ---- module detect_language ------------------------------------------------------------------------------

    private static final Pattern VIETNAMESE_LETTER = Pattern.compile(
            "[ăâđêôơưàáạảãằắặẳẵầấậẩẫèéẹẻẽềếệểễìíịỉĩòóọỏõồốộổỗờớợởỡùúụủũừứựửữỳýỵỷỹ]",
            Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE);
    private static final Pattern ENGLISH_WORD = Pattern.compile(
            "\\b(the|is|are|what|how|why|when|where|who|which|of|and|to|in|for|does|do|can|about)\\b",
            Pattern.CASE_INSENSITIVE);

    private static void detectLanguage(PipelineState state) {
        String language = detectLanguage(state.question());
        if (language == null) {
            return;
        }
        state.setLanguage(language);
        state.setLanguageHint(language.equals("vi") ? "Trả lời bằng tiếng Việt." : "Answer in English.");
    }

    /**
     * Heuristic khong goi LLM: co chu rieng tieng Viet (dau, d-gach) thi "vi"; khong dau ma co tu English thong dung
     * (tu 2 tu tro len) thi "en"; con lai null (khong doan, de tranh nham tieng Viet khong dau thanh tieng Anh).
     */
    static String detectLanguage(String text) {
        if (text == null || text.isBlank()) {
            return null;
        }
        if (VIETNAMESE_LETTER.matcher(text).find()) {
            return "vi";
        }
        int english = 0;
        var m = ENGLISH_WORD.matcher(text);
        while (m.find()) {
            english++;
        }
        return english >= 2 ? "en" : null;
    }

    private static Integer intParam(Map<String, Object> params, String key) {
        return params.get(key) instanceof Number n ? n.intValue() : null;
    }

    /** Chi cho test (H2). */
    void setDefaultMaxDistance(double defaultMaxDistance) {
        this.defaultMaxDistance = defaultMaxDistance;
    }

    /** Chi cho test (P0 12/12). */
    void setDefaultGateOnly(boolean defaultGateOnly) {
        this.defaultGateOnly = defaultGateOnly;
    }

    /** Chi cho test (TASK-77b). */
    void setHardenedContext(boolean hardenedContext) {
        this.hardenedContext = hardenedContext;
    }
}
