package com.conduit.backendgateway.rag;

import static org.assertj.core.api.Assertions.assertThat;

import com.conduit.backendgateway.repository.KnowledgeBaseRepository.RetrievedChunk;
import java.util.List;
import org.junit.jupiter.api.Test;

/** RRF chuan (Cormack 2009, k = 60): cung cong thuc voi thi nghiem TASK-82. */
class RrfFusionTest {

    private static RetrievedChunk c(String file, int index) {
        return new RrfFusion.Fused("t-" + file + "-" + index, file, index, 0.5, 0.0);
    }

    @Test
    void scoreIsTheSumOfOneOverSixtyPlusRankAcrossTheListsThatContainTheChunk() {
        // a#0: hang 1 o vector + hang 3 o graph = 1/61 + 1/63; b#0 chi hang 2 o vector = 1/62; c#0 hang 1 o graph = 1/61.
        List<RetrievedChunk> fused = RrfFusion.fuse(
                List.of(c("a", 0), c("b", 0)), List.of(c("c", 0), c("x", 9), c("a", 0)), 10);

        assertThat(fused).extracting(RetrievedChunk::getSourceFile).containsExactly("a", "c", "b", "x");
        assertThat(((RrfFusion.Fused) fused.get(0)).rrf()).isCloseTo(1.0 / 61 + 1.0 / 63, org.assertj.core.data.Offset.offset(1e-12));
        assertThat(((RrfFusion.Fused) fused.get(2)).rrf()).isCloseTo(1.0 / 62, org.assertj.core.data.Offset.offset(1e-12));
    }

    @Test
    void sameFileAndIndexIsOneChunkAndDifferentIndexIsAnotherChunk() {
        List<RetrievedChunk> fused = RrfFusion.fuse(List.of(c("a", 0), c("a", 1)), List.of(c("a", 1)), 10);

        assertThat(fused).hasSize(2);
        assertThat(fused.get(0).getChunkIndex()).isEqualTo(1); // co mat o ca hai danh sach
    }

    @Test
    void tiesGoToTheChunkThatComesFirstInTheFirstList() {
        // a#0 hang 1 vector va b#0 hang 1 graph cung 1/61: vector dung truoc.
        List<RetrievedChunk> fused = RrfFusion.fuse(List.of(c("a", 0)), List.of(c("b", 0)), 10);

        assertThat(fused).extracting(RetrievedChunk::getSourceFile).containsExactly("a", "b");
    }

    @Test
    void resultIsCutAtTheLimitAndDistanceRunsFromZeroForTopInBothLists() {
        List<RetrievedChunk> fused = RrfFusion.fuse(
                List.of(c("a", 0), c("b", 0), c("c", 0)), List.of(c("a", 0), c("d", 0)), 2);

        assertThat(fused).hasSize(2);
        assertThat(fused.get(0).getDistance()).isEqualTo(0.0);   // hang 1 o ca hai danh sach
        assertThat(fused.get(1).getDistance()).isGreaterThan(0.0).isLessThan(1.0);
    }

    @Test
    void anEmptyOrNullListFallsBackToTheOther() {
        assertThat(RrfFusion.fuse(List.of(), List.of(c("g", 0), c("h", 0)), 5))
                .extracting(RetrievedChunk::getSourceFile).containsExactly("g", "h");
        assertThat(RrfFusion.fuse(List.of(c("v", 0)), null, 5)).hasSize(1);
        assertThat(RrfFusion.fuse(List.of(), List.of(), 5)).isEmpty();
    }

    @Test
    void theSameChunkRepeatedInOneListIsCountedOnceSoDistanceNeverGoesNegative() {
        // Tai lai cung file tao ban trung (file, so doan) trong mot danh sach: khong duoc cong diem hai lan.
        List<RetrievedChunk> fused = RrfFusion.fuse(
                List.of(c("a", 0), c("a", 0), c("b", 0)), List.of(c("a", 0), c("a", 0)), 10);

        assertThat(fused).extracting(RetrievedChunk::getSourceFile).containsExactly("a", "b");
        assertThat(fused.get(0).getDistance()).isEqualTo(0.0);
        assertThat(fused).allMatch(f -> f.getDistance() >= 0.0);
        assertThat(((RrfFusion.Fused) fused.get(1)).rrf()).isCloseTo(1.0 / 62, org.assertj.core.data.Offset.offset(1e-12));
    }

    // ---- K2a: vector + BM25 ---------------------------------------------------------------------------------------

    private static RetrievedChunk d(String text, String file, int index, double cosine) {
        return new RrfFusion.Fused(text, file, index, cosine, 0.0);
    }

    @Test
    void vectorBm25FusionKeepsTheRealCosineDistanceInsteadOfAnRrfDistance() {
        // a#0: hang 2 vector + hang 1 BM25 -> 1/62 + 1/61, dung dau; k#5 chi co o BM25 (doan chi khop tu khoa).
        List<RetrievedChunk> fused = RrfFusion.fuseKeepingDistance(
                List.of(d("v", "b.txt", 0, 0.30), d("a", "a.txt", 0, 0.40)),
                List.of(d("a", "a.txt", 0, 0.40), d("k", "k.txt", 5, 0.82)), 10);

        assertThat(fused).extracting(RetrievedChunk::getChunkText).containsExactly("a", "v", "k");
        assertThat(fused).extracting(RetrievedChunk::getDistance).containsExactly(0.40, 0.30, 0.82);
        assertThat(((RrfFusion.Fused) fused.get(0)).rrf())
                .isCloseTo(1.0 / 62 + 1.0 / 61, org.assertj.core.data.Offset.offset(1e-12));
    }

    @Test
    void vectorBm25FusionDoesNotMergeTwoFilesWithTheSameNameAndIndex() {
        // Hai tai lieu khac nhau cung ten "quy-che.txt", cung doan so 0: phai la hai doan, khong gop diem RRF.
        List<RetrievedChunk> fused = RrfFusion.fuseKeepingDistance(
                List.of(d("ban 2024", "quy-che.txt", 0, 0.2)), List.of(d("ban 2025", "quy-che.txt", 0, 0.5)), 10);

        assertThat(fused).extracting(RetrievedChunk::getChunkText).containsExactly("ban 2024", "ban 2025");
    }

    @Test
    void vectorBm25FusionRespectsTheLimitAndTiesGoToTheVectorList() {
        List<RetrievedChunk> fused = RrfFusion.fuseKeepingDistance(
                List.of(d("v1", "a.txt", 0, 0.1), d("v2", "a.txt", 1, 0.2)),
                List.of(d("b1", "b.txt", 0, 0.9), d("b2", "b.txt", 1, 0.9)), 3);

        assertThat(fused).extracting(RetrievedChunk::getChunkText).containsExactly("v1", "b1", "v2");
    }
}
