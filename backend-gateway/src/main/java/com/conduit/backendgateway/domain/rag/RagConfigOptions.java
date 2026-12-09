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
            "auto", Set.of("chunk_size", "overlap"),
            "fixed", Set.of("chunk_size", "overlap"),
            "recursive", Set.of("chunk_size", "overlap"),
            "structure", Set.of("chunk_size", "overlap", "min_size"),
            "semantic", Set.of("chunk_size", "min_size", "breakpoint_percentile", "buffer"));

    /** Cac buoc pipeline tuyen tinh (TASK-80), theo DUNG thu tu chay. */
    public static final List<String> PIPELINE_STEPS =
            List.of("analyze_query", "retrieve", "build_context", "call_llm");

    /** Bat/tat mac dinh khi creator khong gui buoc do. Phan tich cau hoi tat de khong ton them 1 luot LLM. */
    public static final Map<String, Boolean> PIPELINE_DEFAULTS = Map.of(
            "analyze_query", false,
            "retrieve", true,
            "build_context", true,
            "call_llm", true);

    public static final int TOP_K_MIN = 1;
    public static final int TOP_K_MAX = 20;
    public static final int TOP_K_DEFAULT = 5;

    public static final int CHUNK_SIZE_MIN = 100;
    public static final int CHUNK_SIZE_MAX = 4000;
    public static final int MAX_PARAMS = 10;
}
