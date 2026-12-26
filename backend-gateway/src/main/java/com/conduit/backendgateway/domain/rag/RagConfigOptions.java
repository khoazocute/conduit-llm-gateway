package com.conduit.backendgateway.domain.rag;

import java.util.List;
import java.util.Map;
import java.util.Set;

/** Mot cho duy nhat khai bao cac gia tri cau hinh RAG hop le (backend + frontend doi chieu). */
public final class RagConfigOptions {

    private RagConfigOptions() {
    }

    /**
     * Phuong phap chunking (D21 (b)). Trung dung chuoi ma ai-service (chunking.METHOD_PARAMS) nhan.
     * K4: "auto" = ai-service tu chon structure (van ban co tieu de ro) hoac fixed (chunking.detect_structure);
     * la mac dinh cua form cho cau hinh moi.
     */
    public static final Set<String> CHUNKING_METHODS =
            Set.of("auto", "fixed", "recursive", "structure", "semantic");

    /**
     * Khoa tham so cho phep trong chunking.params theo tung phuong phap (ten phia Conduit; backend
     * doi sang ten cua ai-service o ChunkingParams.forAiService). Khoa la se bi tu choi o day thay
     * vi de ai-service tra 422 luc nap tai lieu.
     */
    public static final Map<String, Set<String>> CHUNKING_PARAMS = Map.of(
            // auto chi nhan tham so ma CA structure lan fixed deu hieu (ai-service chunking.AUTO_PARAMS).
            // metadata_prefix (K2b, boolean, moi phuong phap): embedding "ten tai lieu + cac cap tieu de + noi dung";
            // khong phai tham so chunker (ChunkingParams tach ra), doi gia tri thi phai nap lai tai lieu.
            "auto", Set.of("chunk_size", "overlap", "metadata_prefix"),
            "fixed", Set.of("chunk_size", "overlap", "metadata_prefix"),
            "recursive", Set.of("chunk_size", "overlap", "metadata_prefix"),
            "structure", Set.of("chunk_size", "overlap", "min_size", "metadata_prefix"),
            "semantic", Set.of("chunk_size", "min_size", "breakpoint_percentile", "buffer", "metadata_prefix"));

    /**
     * Danh muc module cua pipeline (D21 (c)), theo thu tu CHUAN. Creator co the doi thu tu tren giao dien, mien la
     * thoa luat o AgentRagConfigService.normalizePipeline (chi kiem cac buoc dang bat).
     */
    public static final List<String> PIPELINE_STEPS = List.of(
            "detect_language", "rewrite_query", "recall_memory", "retrieve", "filter_relevance",
            "build_context", "web_search", "call_llm");

    /** Ten cu van duoc nhan (cau hinh da luu truoc 07/12 dung analyze_query); khi luu se doi sang ten moi. */
    public static final Map<String, String> STEP_ALIASES = Map.of("analyze_query", "rewrite_query");

    /**
     * Bat/tat mac dinh khi creator khong gui buoc do. rewrite_query tat de khong ton them 1 luot LLM;
     * detect_language/recall_memory tat. filter_relevance BAT (09/12): moi agent theo che do "uu tien tai lieu",
     * nguong mac dinh app.rag.relevance.max-distance (hieu chinh, xem application.yml). web_search BAT (12/12, H5):
     * khi tai lieu khong co thong tin thi de nghi nguoi dung tim tren web (chi khi filter_relevance bat).
     */
    public static final Map<String, Boolean> PIPELINE_DEFAULTS = Map.of(
            "web_search", true,
            "detect_language", false,
            "rewrite_query", false,
            "recall_memory", false,
            "retrieve", true,
            "filter_relevance", true,
            "build_context", true,
            "call_llm", true);

    /** Kieu tham so cua module. */
    public enum ParamType { INT, NUMBER, BOOLEAN }

    /** Mot tham so cua module: kieu va khoang gia tri (min/max bo qua voi BOOLEAN). */
    public record ParamSpec(ParamType type, double min, double max) {
    }

    /** Tham so cho phep cua tung module; module khong co trong map thi khong nhan tham so nao. */
    public static final Map<String, Map<String, ParamSpec>> STEP_PARAMS = Map.of(
            "rewrite_query", Map.of(
                    "use_history", new ParamSpec(ParamType.BOOLEAN, 0, 0),
                    "history_turns", new ParamSpec(ParamType.INT, 1, 10)),
            "recall_memory", Map.of(
                    "top_k", new ParamSpec(ParamType.INT, 1, 5)),
            // bm25 (K2a): true = kho vector tim lai vector + BM25 Okapi (RRF k = 60, moi nhanh 50 doan); chi voi
            // kb_type vector (kiem o AgentRagConfigService.normalize). bm25_metadata (K2b): BM25 tim tren tien to metadata
            // (ten tai lieu + tieu de) + noi dung; can bm25 = true; khong ton phi, khong can nap lai (doan tu V17).
            "retrieve", Map.of(
                    "top_k", new ParamSpec(ParamType.INT, 1, 20),
                    "context_chars", new ParamSpec(ParamType.INT, 500, 20000),
                    "bm25", new ParamSpec(ParamType.BOOLEAN, 0, 0),
                    "bm25_metadata", new ParamSpec(ParamType.BOOLEAN, 0, 0)),
            "filter_relevance", Map.of(
                    "max_distance", new ParamSpec(ParamType.NUMBER, 0.01, 2.0),
                    "gate_only", new ParamSpec(ParamType.BOOLEAN, 0, 0)));

    public static final int TOP_K_MIN = 1;
    public static final int TOP_K_MAX = 20;
    public static final int TOP_K_DEFAULT = 5;

    public static final int CHUNK_SIZE_MIN = 100;
    public static final int CHUNK_SIZE_MAX = 4000;
    public static final int MAX_PARAMS = 10;
}
