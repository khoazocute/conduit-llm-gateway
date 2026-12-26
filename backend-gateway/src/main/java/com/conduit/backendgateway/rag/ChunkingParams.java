package com.conduit.backendgateway.rag;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Set;

/**
 * Doi tham so chunking cua {@code rag_config} (chunk_size, overlap, ...) sang ten ai-service
 * (chunking.METHOD_PARAMS): fixed/recursive/structure dung {@code size}; semantic khong co overlap
 * va gioi han doan la {@code max_size}. Tham so khac (min_size, breakpoint_percentile, buffer)
 * giu nguyen ten.
 */
public final class ChunkingParams {

    private static final Set<String> SIZE_METHODS = Set.of("auto", "fixed", "recursive", "structure");

    private ChunkingParams() {
    }

    /**
     * K2b: tuy chon "tien to metadata truoc embedding". Nam trong chunking.params de chunking_used ghi lai (runner so
     * cau hinh kho bang method + params) nhung KHONG phai tham so cua chunker: gui ai-service o truong rieng.
     */
    public static final String METADATA_PREFIX = "metadata_prefix";

    public static boolean metadataPrefix(Map<String, Object> params) {
        return params != null && Boolean.TRUE.equals(params.get(METADATA_PREFIX));
    }

    public static Map<String, Object> forAiService(String method, Map<String, Object> params) {
        Map<String, Object> out = new LinkedHashMap<>();
        if (params == null) {
            return out;
        }
        for (Map.Entry<String, Object> entry : params.entrySet()) {
            String key = entry.getKey();
            switch (key) {
                case "chunk_size" -> out.put(SIZE_METHODS.contains(method) ? "size" : "max_size", entry.getValue());
                case "overlap" -> {
                    if (SIZE_METHODS.contains(method)) {
                        out.put("overlap", entry.getValue());
                    }
                }
                case METADATA_PREFIX -> {
                    // gui rieng (xem metadataPrefix), chunker cua ai-service khong nhan khoa nay
                }
                default -> out.put(key, entry.getValue());
            }
        }
        return out;
    }
}
