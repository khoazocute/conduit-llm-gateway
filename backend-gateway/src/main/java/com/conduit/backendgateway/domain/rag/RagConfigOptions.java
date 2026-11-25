package com.conduit.backendgateway.domain.rag;

import java.util.List;
import java.util.Map;
import java.util.Set;

/** Mot cho duy nhat khai bao cac gia tri cau hinh RAG hop le (backend + frontend doi chieu). */
public final class RagConfigOptions {

    private RagConfigOptions() {
    }

    /**
     * Phuong phap chunking (D21 (b)). TAM THOI - phai trung dung chuoi ma ai-service cua Khoa
     * nhan; cap nhat khi Khoa gui ten chinh thuc (docs/tasks/2026-11-16/tasks.md muc 7).
     */
    public static final Set<String> CHUNKING_METHODS = Set.of("fixed", "recursive", "sentence", "semantic");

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
