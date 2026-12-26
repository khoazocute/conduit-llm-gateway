package com.conduit.backendgateway.service;

import static org.assertj.core.api.Assertions.assertThat;

import com.conduit.backendgateway.domain.Agent;
import com.conduit.backendgateway.domain.KnowledgeBase;
import com.conduit.backendgateway.domain.User;
import com.conduit.backendgateway.domain.enums.KbStatus;
import com.conduit.backendgateway.rag.AiServiceClient;
import com.conduit.backendgateway.rag.ChunkEmbeddingResult;
import com.conduit.backendgateway.rag.QueryEmbedding;
import com.conduit.backendgateway.repository.AgentRepository;
import com.conduit.backendgateway.repository.KnowledgeBaseRepository;
import com.conduit.backendgateway.repository.UserRepository;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.UUID;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.support.TransactionTemplate;

/**
 * TASK-57a "dat khi": nap 1 file -> cac doan nam trong kb_chunks DUNG agent_id.
 *
 * Can DB THAT (pgvector): kiem cau INSERT native + CAST(... AS vector) va cot agent_id lay tu dong
 * knowledge_bases. ai-service duoc thay bang ket qua gia - KHONG goi embedding co phi.
 */
@SpringBootTest
class KnowledgeBaseChunkPersistenceTest {

    @Autowired
    private UserRepository userRepository;
    @Autowired
    private AgentRepository agentRepository;
    @Autowired
    private KnowledgeBaseRepository knowledgeBaseRepository;
    @Autowired
    private TransactionTemplate transactionTemplate;
    @Autowired
    private JdbcTemplate jdbc;

    private final List<UUID> users = new ArrayList<>();
    private final List<UUID> agents = new ArrayList<>();

    @AfterEach
    void cleanUp() {
        for (UUID agentId : agents) {
            jdbc.update("DELETE FROM kb_chunks WHERE agent_id = ?", agentId);
            jdbc.update("DELETE FROM knowledge_bases WHERE agent_id = ?", agentId);
            jdbc.update("DELETE FROM agents WHERE id = ?", agentId);
        }
        for (UUID userId : users) {
            jdbc.update("DELETE FROM users WHERE id = ?", userId);
        }
    }

    @Test
    void chunksAreStoredAsVectorsUnderTheFilesOwnAgent() {
        UUID agentA = newAgent("A");
        UUID agentB = newAgent("B");
        UUID kbA = newKnowledgeBase(agentA, "a.txt");

        ingestionWithFakeEmbeddings(List.of("doan mot cua A", "doan hai cua A", "doan ba cua A"))
                .process(kbA, "a.txt", new byte[] {1});

        assertThat(knowledgeBaseRepository.findById(kbA).orElseThrow().getStatus()).isEqualTo(KbStatus.ready);
        assertThat(knowledgeBaseRepository.countChunks(kbA)).isEqualTo(3);
        assertThat(jdbc.queryForList(
                "SELECT DISTINCT agent_id FROM kb_chunks WHERE knowledge_base_id = ?", UUID.class, kbA))
                .containsExactly(agentA);
        assertThat(jdbc.queryForList(
                "SELECT chunk_index FROM kb_chunks WHERE knowledge_base_id = ? ORDER BY chunk_index",
                Integer.class, kbA)).containsExactly(0, 1, 2);
        assertThat(jdbc.queryForObject(
                "SELECT DISTINCT vector_dims(embedding) FROM kb_chunks WHERE knowledge_base_id = ?",
                Integer.class, kbA)).isEqualTo(1536);
        assertThat(jdbc.queryForObject(
                "SELECT DISTINCT source_file FROM kb_chunks WHERE knowledge_base_id = ?", String.class, kbA))
                .isEqualTo("a.txt");
        // Loc theo agent_id cua B khong thay doan nao cua A.
        assertThat(jdbc.queryForObject("SELECT count(*) FROM kb_chunks WHERE agent_id = ?", Long.class, agentB))
                .isZero();
    }

    @Test
    void retrievalReturnsNearestChunksOfTheAgentOnlyEvenWhenAnotherAgentMatchesBetter() {
        // TASK-57b: vector "mot huong" (dimension d = 1, con lai 0) -> cosine phan biet ro rang.
        UUID agentA = newAgent("A");
        UUID agentB = newAgent("B");
        assertThat(knowledgeBaseRepository.hasReadyChunks(agentA)).isFalse();

        UUID kbA = newKnowledgeBase(agentA, "a.txt");
        ingestion(List.of(chunk(0, "A noi ve dim 0", axis(0)), chunk(1, "A noi ve dim 1", axis(1)),
                chunk(2, "A noi ve dim 2", axis(2)))).process(kbA, "a.txt", new byte[] {1});
        UUID kbB = newKnowledgeBase(agentB, "b.txt");
        // Doan cua B TRUNG HUONG cau hoi (khop hon moi doan cua A) - van khong duoc tra cho A.
        ingestion(List.of(chunk(0, "B bi mat", axis(1)))).process(kbB, "b.txt", new byte[] {1});

        String query = KnowledgeBaseIngestionService.toVectorLiteral(mix(1, 0.9, 0, 0.3));
        List<KnowledgeBaseRepository.RetrievedChunk> top2 =
                knowledgeBaseRepository.findNearestChunks(agentA, query, 2);

        assertThat(knowledgeBaseRepository.hasReadyChunks(agentA)).isTrue();
        assertThat(top2).extracting(KnowledgeBaseRepository.RetrievedChunk::getChunkText)
                .containsExactly("A noi ve dim 1", "A noi ve dim 0");
        assertThat(top2.get(0).getDistance()).isLessThan(top2.get(1).getDistance());
        assertThat(top2.get(0).getSourceFile()).isEqualTo("a.txt");
        assertThat(knowledgeBaseRepository.findNearestChunks(agentA, query, 10))
                .extracting(KnowledgeBaseRepository.RetrievedChunk::getChunkText)
                .hasSize(3).doesNotContain("B bi mat");
    }

    @Test
    void chunksOfAFileThatIsNotReadyAreNeverRetrieved() {
        UUID agent = newAgent("C");
        UUID kb = newKnowledgeBase(agent, "c.txt");
        ingestion(List.of(chunk(0, "C", axis(0)))).process(kb, "c.txt", new byte[] {1});
        jdbc.update("UPDATE knowledge_bases SET status = 'processing' WHERE id = ?", kb);

        assertThat(knowledgeBaseRepository.hasReadyChunks(agent)).isFalse();
        assertThat(knowledgeBaseRepository.findNearestChunks(
                agent, KnowledgeBaseIngestionService.toVectorLiteral(axis(0)), 5)).isEmpty();
    }

    // K4 (V9): chunking_used luu/doc lai dung kieu jsonb; deleteChunks chi xoa doan cua MOT file.
    @Test
    void chunkingUsedRoundTripsAsJsonbAndDeleteChunksTouchesOnlyThatFile() {
        UUID agentA = newAgent("D");
        UUID agentB = newAgent("E");
        UUID kbA1 = newKnowledgeBase(agentA, "a1.txt");
        UUID kbA2 = newKnowledgeBase(agentA, "a2.txt");
        UUID kbB = newKnowledgeBase(agentB, "b.txt");
        KnowledgeBase a1 = knowledgeBaseRepository.findById(kbA1).orElseThrow();
        a1.setChunkingUsed(new com.conduit.backendgateway.domain.rag.ChunkingUsed(
                com.conduit.backendgateway.domain.rag.KbType.hybrid, "auto", null, java.util.Map.of("chunk_size", 1000)));
        knowledgeBaseRepository.saveAndFlush(a1);
        for (UUID kb : List.of(kbA1, kbA2, kbB)) {
            ingestion(List.of(chunk(0, "x", axis(0)), chunk(1, "y", axis(1)))).process(kb, "f.txt", new byte[] {1});
        }

        assertThat(knowledgeBaseRepository.findById(kbA1).orElseThrow().getChunkingUsed()).isEqualTo(
                new com.conduit.backendgateway.domain.rag.ChunkingUsed(
                        com.conduit.backendgateway.domain.rag.KbType.hybrid, "auto", null,
                        java.util.Map.of("chunk_size", 1000)));
        // Khoa JSON dung hop dong V9 (snake_case, khong ghi method khi chua co).
        assertThat(jdbc.queryForObject("SELECT chunking_used->>'kb_type' || '/' || (chunking_used->>'requested_method')"
                + " || '/' || ((chunking_used->>'method') IS NOT NULL)::text FROM knowledge_bases WHERE id = ?", String.class, kbA1))
                .isEqualTo("hybrid/auto/false");
        assertThat(knowledgeBaseRepository.findById(kbA2).orElseThrow().getChunkingUsed()).isNull();

        assertThat(knowledgeBaseRepository.deleteChunks(kbA1)).isEqualTo(2);
        assertThat(knowledgeBaseRepository.countChunks(kbA1)).isZero();
        assertThat(knowledgeBaseRepository.countChunks(kbA2)).isEqualTo(2);
        assertThat(knowledgeBaseRepository.countChunks(kbB)).isEqualTo(2);
        assertThat(knowledgeBaseRepository.deleteChunks(kbA1)).isZero(); // xoa lai: idempotent
    }

    // K2a/K2b: BM25 tinh trong SQL that (V16/V17) - loc agent, file ready; tien to metadata chi dung khi withContext.
    @Test
    void bm25SearchesOnlyReadyChunksOfTheAgentAndKeepsTheCosineDistance() {
        UUID agentA = newAgent("F");
        UUID agentB = newAgent("G");
        UUID kbA = newKnowledgeBase(agentA, "a.txt");
        ingestion(List.of(chunk(0, "Tran dau ket thuc 2-1", axis(0)), chunk(1, "Gia vang hom nay tang", axis(1)),
                chunk(2, "Thoi tiet mua nhieu", axis(2)))).process(kbA, "a.txt", new byte[] {1});
        UUID kbB = newKnowledgeBase(agentB, "b.txt");
        ingestion(List.of(chunk(0, "Gia vang gia vang gia vang bi mat", axis(1)))).process(kbB, "b.txt", new byte[] {1});
        UUID kbA2 = newKnowledgeBase(agentA, "a2.txt");
        ingestion(List.of(chunk(0, "Gia vang ban nhap", axis(1)))).process(kbA2, "a2.txt", new byte[] {1});
        jdbc.update("UPDATE knowledge_bases SET status = 'processing' WHERE id = ?", kbA2);

        String query = KnowledgeBaseIngestionService.toVectorLiteral(axis(1));
        List<KnowledgeBaseRepository.LexicalChunk> hits =
                knowledgeBaseRepository.findBm25Chunks(agentA, "GIÁ VÀNG?", query, 10, false);

        // "GIÁ VÀNG" -> "giá", "vàng": khong khop "Gia vang" khong dau (tach tu khong bo dau, nhu offline).
        assertThat(hits).isEmpty();
        hits = knowledgeBaseRepository.findBm25Chunks(agentA, "gia VANG", query, 10, false);
        assertThat(hits).extracting(KnowledgeBaseRepository.RetrievedChunk::getChunkText)
                .containsExactly("Gia vang hom nay tang");
        assertThat(hits.get(0).getDistance()).isCloseTo(0.0, org.assertj.core.api.Assertions.within(1e-6));
        assertThat(hits.get(0).getScore()).isPositive();
        assertThat(hits.get(0).getSourceFile()).isEqualTo("a.txt");
        assertThat(knowledgeBaseRepository.findBm25Chunks(agentB, "gia vang", query, 10, false))
                .extracting(KnowledgeBaseRepository.RetrievedChunk::getChunkText)
                .containsExactly("Gia vang gia vang gia vang bi mat");
        assertThat(knowledgeBaseRepository.findBm25Chunks(agentA, "khong co tu nao", query, 10, false)).isEmpty();
    }

    @Test
    void metadataIsStoredBesideTheOriginalTextAndBm25UsesThePrefixOnlyWhenAsked() {
        UUID agent = newAgent("H");
        UUID kb = newKnowledgeBase(agent, "luat.txt");
        ingestion(List.of(
                new ChunkEmbeddingResult.Chunk(0, "Lan dat, chiem dat, huy hoai dat.", axis(0),
                        "Luat Dat dai > Chuong II > Dieu 12", java.util.Map.of("heading", "Dieu 12",
                        "heading_path", List.of("Chuong II", "Dieu 12")), 40, 73),
                new ChunkEmbeddingResult.Chunk(1, "Nha nuoc giao dat.", axis(1), null, null, null, null)))
                .process(kb, "luat.txt", new byte[] {1});

        java.util.Map<String, Object> row = jdbc.queryForMap("SELECT chunk_text, context_prefix,"
                + " chunk_metadata->'heading_path'->>1 AS last_heading, start_char, end_char FROM kb_chunks"
                + " WHERE knowledge_base_id = ? AND chunk_index = 0", kb);
        assertThat(row).containsEntry("chunk_text", "Lan dat, chiem dat, huy hoai dat.")
                .containsEntry("context_prefix", "Luat Dat dai > Chuong II > Dieu 12")
                .containsEntry("last_heading", "Dieu 12").containsEntry("start_char", 40).containsEntry("end_char", 73);
        assertThat(jdbc.queryForObject("SELECT context_prefix IS NULL AND chunk_metadata IS NULL AND start_char IS NULL"
                + " AND lexical_ctx_len = lexical_len FROM kb_chunks WHERE knowledge_base_id = ? AND chunk_index = 1",
                Boolean.class, kb)).isTrue();

        String query = KnowledgeBaseIngestionService.toVectorLiteral(axis(0));
        assertThat(knowledgeBaseRepository.findBm25Chunks(agent, "dieu 12", query, 10, false)).isEmpty();
        List<KnowledgeBaseRepository.LexicalChunk> withPrefix =
                knowledgeBaseRepository.findBm25Chunks(agent, "dieu 12", query, 10, true);
        // Tra ve noi dung GOC (khong kem tien to) de trich dan.
        assertThat(withPrefix).extracting(KnowledgeBaseRepository.RetrievedChunk::getChunkText)
                .containsExactly("Lan dat, chiem dat, huy hoai dat.");
    }

    // K5: metadata cho man hinh thu truy hoi; md5 cua PostgreSQL phai trung md5 UTF-8 cua Java (tieng Viet co dau).
    @Test
    void chunkMetadataLookupMatchesJavaMd5AndStaysInsideTheAgent() {
        UUID agent = newAgent("I");
        UUID other = newAgent("J");
        String text = "Điều 11. Hành vi bị nghiêm cấm: lấn đất, chiếm đất.";
        UUID kb = newKnowledgeBase(agent, "luat.txt");
        ingestion(List.of(new ChunkEmbeddingResult.Chunk(4, text, axis(0), "Luật > Chương II > Điều 11",
                java.util.Map.of("heading_path", List.of("Chương II", "Điều 11")), 432, 669)))
                .process(kb, "luat.txt", new byte[] {1});
        UUID kbOther = newKnowledgeBase(other, "luat.txt");
        ingestion(List.of(new ChunkEmbeddingResult.Chunk(4, text, axis(0), "Bi mat", null, 0, 1)))
                .process(kbOther, "luat.txt", new byte[] {1});

        List<KnowledgeBaseRepository.ChunkMetadata> found =
                knowledgeBaseRepository.findChunkMetadata(agent, List.of(4, 7), List.of("luat.txt", "x.txt"));

        assertThat(found).singleElement().satisfies(m -> {
            assertThat(m.getTextHash()).isEqualTo(RagRetrievalTestService.md5(text));
            assertThat(m.getContextPrefix()).isEqualTo("Luật > Chương II > Điều 11");
            assertThat(m.getHeadingPath()).contains("Chương II");
            assertThat(m.getStartChar()).isEqualTo(432);
            assertThat(m.getEndChar()).isEqualTo(669);
        });
    }

    private static List<Double> axis(int dimension) {
        return mix(dimension, 1.0, dimension, 1.0);
    }

    // Vector 1536 chieu, chi 2 thanh phan khac 0.
    private static List<Double> mix(int d1, double v1, int d2, double v2) {
        List<Double> v = new ArrayList<>(Collections.nCopies(1536, 0.0));
        v.set(d2, v2);
        v.set(d1, v1);
        return v;
    }

    private static ChunkEmbeddingResult.Chunk chunk(int index, String text, List<Double> embedding) {
        return new ChunkEmbeddingResult.Chunk(index, text, embedding);
    }

    private KnowledgeBaseIngestionService ingestion(List<ChunkEmbeddingResult.Chunk> chunks) {
        return new KnowledgeBaseIngestionService(knowledgeBaseRepository,
                new FakeAiService(new ChunkEmbeddingResult("fake", 0, chunks)), transactionTemplate);
    }

    private record FakeAiService(ChunkEmbeddingResult result) implements AiServiceClient {
        @Override
        public ChunkEmbeddingResult chunkAndEmbed(String fileName, byte[] data) {
            return result;
        }

        @Override
        public QueryEmbedding embedQuery(String text) {
            throw new UnsupportedOperationException();
        }
    }

    private KnowledgeBaseIngestionService ingestionWithFakeEmbeddings(List<String> texts) {
        List<ChunkEmbeddingResult.Chunk> chunks = new ArrayList<>();
        for (int i = 0; i < texts.size(); i++) {
            chunks.add(new ChunkEmbeddingResult.Chunk(i, texts.get(i), Collections.nCopies(1536, 0.001 * (i + 1))));
        }
        return ingestion(chunks);
    }

    private UUID newAgent(String label) {
        User creator = new User();
        creator.setEmail("kb-test-" + UUID.randomUUID() + "@conduit.test");
        creator.setFullName("KB test creator " + label);
        UUID creatorId = userRepository.saveAndFlush(creator).getId();
        users.add(creatorId);

        Agent agent = new Agent();
        agent.setCreatorId(creatorId);
        agent.setTitle("KB test agent " + label);
        UUID agentId = agentRepository.saveAndFlush(agent).getId();
        agents.add(agentId);
        return agentId;
    }

    private UUID newKnowledgeBase(UUID agentId, String fileName) {
        KnowledgeBase kb = new KnowledgeBase();
        kb.setAgentId(agentId);
        kb.setFileName(fileName);
        kb.setFileUrl("s3://conduit-kb/test/" + fileName);
        return knowledgeBaseRepository.saveAndFlush(kb).getId();
    }
}
