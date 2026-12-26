package com.conduit.backendgateway.rag;

import com.conduit.backendgateway.repository.KnowledgeBaseRepository.RetrievedChunk;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Gop hai danh sach xep hang (vector, graph) bang Reciprocal Rank Fusion chuan (Cormack, Clarke, Buettcher,
 * SIGIR 2009): diem = tong 1/(K + hang) tren cac danh sach chua doan do (hang tinh tu 1). Cung cong thuc voi
 * thi nghiem TASK-82 (docs/tasks/2026-11-16/log-hung.md). KHAC ban RRF cua Coze Studio (lay diem lon nhat).
 * Khoa gop = (source_file, chunk_index); hoa diem: doan dung truoc trong danh sach thu nhat (vector).
 */
public final class RrfFusion {

    public static final int K = 60;

    private RrfFusion() {
    }

    /** Doan sau khi gop. distance = 1 - rrf/maxRrf (0 = ca hai danh sach xep dau; cang lon cang xa). */
    public record Fused(String chunkText, String sourceFile, Integer chunkIndex, Double distance, double rrf)
            implements RetrievedChunk {
        @Override
        public String getChunkText() {
            return chunkText;
        }

        @Override
        public String getSourceFile() {
            return sourceFile;
        }

        @Override
        public Integer getChunkIndex() {
            return chunkIndex;
        }

        @Override
        public Double getDistance() {
            return distance;
        }
    }

    public static List<RetrievedChunk> fuse(List<RetrievedChunk> first, List<RetrievedChunk> second, int limit) {
        Map<String, double[]> scores = new LinkedHashMap<>(); // [rrf, thu tu xuat hien]
        Map<String, RetrievedChunk> byKey = new LinkedHashMap<>();
        add(first, scores, byKey);
        add(second, scores, byKey);
        double maxRrf = 2.0 / (K + 1);
        List<String> keys = new ArrayList<>(scores.keySet());
        keys.sort(Comparator.<String>comparingDouble(k -> -scores.get(k)[0]).thenComparingDouble(k -> scores.get(k)[1]));
        List<RetrievedChunk> out = new ArrayList<>();
        for (String key : keys) {
            if (out.size() >= limit) {
                break;
            }
            RetrievedChunk c = byKey.get(key);
            double rrf = scores.get(key)[0];
            out.add(new Fused(c.getChunkText(), c.getSourceFile(), c.getChunkIndex(),
                    Math.round((1.0 - rrf / maxRrf) * 10000.0) / 10000.0, rrf));
        }
        return out;
    }

    /**
     * K2a: gop vector + BM25 (cung kho, cung bang kb_chunks). Khac {@link #fuse}:
     * <ul>
     *   <li>khoa gop = (file, so doan, NOI DUNG): hai file trung ten cung so doan la hai doan khac nhau, khong gop nham;
     *       cung mot doan o hai nhanh thi noi dung trung nhau nen van gop dung;</li>
     *   <li>distance GIU khoang cach cosine that cua doan (ca hai nhanh deu tra cosine), KHONG doi sang diem RRF: nguong
     *       cua filter_relevance va so lieu thi nghiem deu la cosine.</li>
     * </ul>
     * Thu tu: diem RRF giam dan, hoa thi doan xuat hien truoc (nhanh vector truoc) - nhu eval_retrieval_combo.rrf.
     */
    public static List<RetrievedChunk> fuseKeepingDistance(List<RetrievedChunk> first, List<RetrievedChunk> second,
            int limit) {
        Map<String, double[]> scores = new LinkedHashMap<>();
        Map<String, RetrievedChunk> byKey = new LinkedHashMap<>();
        add(first, scores, byKey, RrfFusion::contentKey);
        add(second, scores, byKey, RrfFusion::contentKey);
        List<String> keys = new ArrayList<>(scores.keySet());
        keys.sort(Comparator.<String>comparingDouble(k -> -scores.get(k)[0]).thenComparingDouble(k -> scores.get(k)[1]));
        List<RetrievedChunk> out = new ArrayList<>();
        for (String key : keys.subList(0, Math.min(limit, keys.size()))) {
            RetrievedChunk c = byKey.get(key);
            out.add(new Fused(c.getChunkText(), c.getSourceFile(), c.getChunkIndex(), c.getDistance(), scores.get(key)[0]));
        }
        return out;
    }

    private static String fileKey(RetrievedChunk c) {
        return c.getSourceFile() + "\u0000" + c.getChunkIndex();
    }

    private static String contentKey(RetrievedChunk c) {
        return fileKey(c) + "\u0000" + c.getChunkText();
    }

    private static void add(List<RetrievedChunk> list, Map<String, double[]> scores, Map<String, RetrievedChunk> byKey) {
        add(list, scores, byKey, RrfFusion::fileKey);
    }

    private static void add(List<RetrievedChunk> list, Map<String, double[]> scores, Map<String, RetrievedChunk> byKey,
            java.util.function.Function<RetrievedChunk, String> keyOf) {
        if (list == null) {
            return;
        }
        int rank = 0;
        // Cung (file, so doan) xuat hien nhieu lan trong MOT danh sach (tai lai cung file) chi tinh 1 lan,
        // o hang cao nhat: neu khong diem RRF vuot muc toi da 2/(K+1) va distance am.
        java.util.Set<String> seen = new java.util.HashSet<>();
        for (RetrievedChunk c : list) {
            String key = keyOf.apply(c);
            if (!seen.add(key)) {
                continue;
            }
            rank++;
            double[] s = scores.computeIfAbsent(key, k -> new double[] {0.0, scores.size()});
            s[0] += 1.0 / (K + rank);
            byKey.putIfAbsent(key, c);
        }
    }
}
