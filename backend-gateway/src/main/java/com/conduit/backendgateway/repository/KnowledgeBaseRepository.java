package com.conduit.backendgateway.repository;

import com.conduit.backendgateway.domain.KnowledgeBase;
import java.util.List;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import org.springframework.transaction.annotation.Transactional;

public interface KnowledgeBaseRepository extends JpaRepository<KnowledgeBase, UUID> {

    // Tai lieu CUA AGENT (creator tai len). File buyer dinh kem trong hoi thoai (K3, conversation_id != NULL)
    // khong bao gio hien o day: creator khong duoc thay tai lieu rieng cua nguoi mua.
    List<KnowledgeBase> findByAgentIdAndConversationIdIsNullOrderByCreatedAtDesc(UUID agentId);

    // K3: file nguoi dung dinh kem trong MOT hoi thoai (chi chu hoi thoai thay, kiem quyen o service).
    List<KnowledgeBase> findByConversationIdOrderByCreatedAtDesc(UUID conversationId);

    long countByConversationId(UUID conversationId);

    // K4: buoc dau khi xoa mot file - truy hoi ngung dung file nay ngay (kb_chunks khong co ON DELETE CASCADE).
    @Modifying
    @Transactional
    @Query(value = "DELETE FROM kb_chunks WHERE knowledge_base_id = :knowledgeBaseId", nativeQuery = true)
    int deleteChunks(@Param("knowledgeBaseId") UUID knowledgeBaseId);

    // kb_chunks chua co entity: cot vector(1536) can kieu rieng cua Hibernate (hibernate-vector),
    // khong dang them dependency chi de ghi. Dung native query co @Param (CLAUDE.md muc 7); vector
    // truyen dang chuoi pgvector '[x,y,...]' roi CAST.
    // agent_id va conversation_id (K3) KHONG nhan tu ben goi ma lay tu chinh dong knowledge_bases: doan luon mang
    // dung agent va dung hoi thoai cua file (tenant isolation, CLAUDE.md muc 7).
    @Modifying
    @Query(
            value = "INSERT INTO kb_chunks"
                    + " (knowledge_base_id, agent_id, conversation_id, chunk_text, chunk_index, embedding, source_file,"
                    + " context_prefix, chunk_metadata, start_char, end_char)"
                    + " SELECT kb.id, kb.agent_id, kb.conversation_id, :chunkText, :chunkIndex,"
                    + " CAST(:embedding AS vector), kb.file_name,"
                    + " CAST(:contextPrefix AS text), CAST(:metadata AS jsonb), CAST(:startChar AS integer),"
                    + " CAST(:endChar AS integer) FROM knowledge_bases kb WHERE kb.id = :knowledgeBaseId",
            nativeQuery = true)
    int insertChunk(
            @Param("knowledgeBaseId") UUID knowledgeBaseId,
            @Param("chunkText") String chunkText,
            @Param("chunkIndex") int chunkIndex,
            @Param("embedding") String embedding,
            @Param("contextPrefix") String contextPrefix,
            @Param("metadata") String metadata,
            @Param("startChar") Integer startChar,
            @Param("endChar") Integer endChar);

    // Doan khong co metadata (test, ai-service cu).
    default int insertChunk(UUID knowledgeBaseId, String chunkText, int chunkIndex, String embedding) {
        return insertChunk(knowledgeBaseId, chunkText, chunkIndex, embedding, null, null, null, null);
    }

    @Query(value = "SELECT count(*) FROM kb_chunks WHERE knowledge_base_id = :knowledgeBaseId",
            nativeQuery = true)
    long countChunks(@Param("knowledgeBaseId") UUID knowledgeBaseId);

    // TASK-57b: agent co tai lieu san sang khong. Khong co thi chat KHONG goi embedding (khong ton
    // phi, request y het luc do thuc nghiem).
    // K3: "tai lieu cua agent" = conversation_id IS NULL. File nguoi mua dinh kem (conversation_id != NULL) KHONG
    // BAO GIO tinh la tai lieu cua agent, o MOI truy van duoi day - neu khong, file cua mot nguoi mua se lo sang
    // nguoi mua khac cua cung agent.
    @Query(value = "SELECT EXISTS (SELECT 1 FROM kb_chunks c JOIN knowledge_bases kb"
            + " ON kb.id = c.knowledge_base_id WHERE c.agent_id = :agentId AND c.conversation_id IS NULL"
            + " AND kb.status = 'ready')",
            nativeQuery = true)
    boolean hasReadyChunks(@Param("agentId") UUID agentId);

    // Agent co tai lieu san sang o BAT KY kho nao (ke ca graph, von khong co dong kb_chunks). Dung de noi
    // "tai lieu khong co thong tin" chi khi agent thuc su co tai lieu.
    @Query(value = "SELECT EXISTS (SELECT 1 FROM knowledge_bases WHERE agent_id = :agentId"
            + " AND conversation_id IS NULL AND status = 'ready')",
            nativeQuery = true)
    boolean hasReadyKnowledgeBase(@Param("agentId") UUID agentId);

    // TASK-57b: top-k doan gan cau hoi nhat (khoang cach cosine, toan tu <=> cua pgvector).
    // Loc CUNG theo agent_id (tenant isolation, CLAUDE.md muc 7) - agentId lay tu hoi thoai phia
    // server, khong bao gio tu noi dung nguoi dung gui.
    // TASK-75 (V5): co index HNSW va hnsw.iterative_scan = relaxed_order (application.yml), ket qua tu index
    // co the hoi sai thu tu -> sap lai o truy van ngoai, dung mau README pgvector ("+ 0" de PostgreSQL 17+
    // khong bo buoc sap xep). Khi planner khong dung index (agent nho, quet theo agent_id) ket qua van chinh xac.
    @Query(value = "WITH nearest AS MATERIALIZED ("
            + " SELECT c.chunk_text AS chunkText, c.source_file AS sourceFile,"
            + " c.chunk_index AS chunkIndex, (c.embedding <=> CAST(:queryEmbedding AS vector)) AS distance"
            + " FROM kb_chunks c JOIN knowledge_bases kb ON kb.id = c.knowledge_base_id"
            + " WHERE c.agent_id = :agentId AND c.conversation_id IS NULL AND kb.status = 'ready'"
            + " ORDER BY distance"
            + " LIMIT :limit)"
            + " SELECT chunkText, sourceFile, chunkIndex, distance FROM nearest ORDER BY distance + 0",
            nativeQuery = true)
    List<RetrievedChunk> findNearestChunks(
            @Param("agentId") UUID agentId,
            @Param("queryEmbedding") String queryEmbedding,
            @Param("limit") int limit);

    // K2a: top doan theo BM25 Okapi (k1 = 1,2, b = 0,75, IDF = ln(1 + (N - df + 0,5) / (df + 0,5))) tren kho cua MOT
    // agent - cung cong thuc experiments/rag/eval_retrieval_combo.py. N, df, do dai trung binh tinh tren dung tap doan ma
    // nhanh vector duoc xem (agent_id, conversation_id IS NULL, tai lieu ready: tenant isolation, CLAUDE.md muc 7).
    // Tu cua cau hoi tach bang cung ham voi doan (conduit_lexical_terms, V16), moi tu tinh mot lan nhu offline.
    // tf lay tu so vi tri cua tu trong tsvector; setweight + ts_filter giu lai DUNG cac tu cua cau hoi truoc khi unnest.
    // K2b: withContext = true -> tim tren "tien to metadata + noi dung" (lexical_ctx_*, V17), ca N, df, do dai trung binh.
    // Bo doan diem 0. distance = khoang cach COSINE that cua doan (khong phai diem BM25) de filter_relevance so voi
    // nguong cosine nhu nhanh vector; score = diem BM25.
    @Query(value = "WITH q AS ("
            + " SELECT array_agg(DISTINCT t) AS terms FROM unnest(tsvector_to_array(conduit_lexical_terms(:question))) t),"
            + " docs AS MATERIALIZED ("
            + " SELECT c.id,"
            + " CASE WHEN :withContext THEN c.lexical_ctx_tsv ELSE c.lexical_tsv END AS lexical_tsv,"
            + " CASE WHEN :withContext THEN c.lexical_ctx_len ELSE c.lexical_len END AS lexical_len"
            + " FROM kb_chunks c JOIN knowledge_bases kb ON kb.id = c.knowledge_base_id"
            + " WHERE c.agent_id = :agentId AND c.conversation_id IS NULL AND kb.status = 'ready'),"
            + " stats AS (SELECT CAST(count(*) AS double precision) AS n,"
            + " CAST(NULLIF(avg(lexical_len), 0) AS double precision) AS avgdl FROM docs),"
            + " hits AS (SELECT d.id, d.lexical_len, u.lexeme, cardinality(u.positions) AS tf FROM docs d CROSS JOIN q"
            + " CROSS JOIN LATERAL unnest(ts_filter(setweight(d.lexical_tsv, 'A', q.terms), CAST('{a}' AS \"char\"[]))) u"
            + " WHERE q.terms IS NOT NULL),"
            + " df AS (SELECT lexeme, CAST(count(*) AS double precision) AS df FROM hits GROUP BY lexeme),"
            + " scored AS (SELECT h.id, sum(ln(1 + (s.n - f.df + 0.5) / (f.df + 0.5))"
            + " * h.tf * 2.2 / (h.tf + 1.2 * (0.25 + 0.75 * h.lexical_len / s.avgdl))) AS score"
            + " FROM hits h JOIN df f ON f.lexeme = h.lexeme CROSS JOIN stats s GROUP BY h.id),"
            + " top AS MATERIALIZED (SELECT id, score FROM scored WHERE score > 0 ORDER BY score DESC, id LIMIT :limit)"
            + " SELECT c.chunk_text AS chunkText, c.source_file AS sourceFile, c.chunk_index AS chunkIndex,"
            + " (c.embedding <=> CAST(:queryEmbedding AS vector)) AS distance, t.score AS score"
            + " FROM top t JOIN kb_chunks c ON c.id = t.id ORDER BY t.score DESC, c.id",
            nativeQuery = true)
    List<LexicalChunk> findBm25Chunks(
            @Param("agentId") UUID agentId,
            @Param("question") String question,
            @Param("queryEmbedding") String queryEmbedding,
            @Param("limit") int limit,
            @Param("withContext") boolean withContext);

    // K3: hoi thoai co file dinh kem san sang khong (khong co thi khong goi embedding cho nguon nay).
    @Query(value = "SELECT EXISTS (SELECT 1 FROM kb_chunks c JOIN knowledge_bases kb ON kb.id = c.knowledge_base_id"
            + " WHERE c.conversation_id = :conversationId AND kb.status = 'ready')",
            nativeQuery = true)
    boolean hasReadyAttachmentChunks(@Param("conversationId") UUID conversationId);

    // K3: top-k doan cua file dinh kem trong DUNG mot hoi thoai. Loc ca conversation_id lan agent_id (phong ho
    // hai lop): conversationId lay tu hoi thoai DA kiem chu so huu o ChatService. Hoi thoai chi co toi da 5 file,
    // 200 doan moi file -> quet chinh xac theo index conversation_id, khong qua HNSW.
    @Query(value = "SELECT c.chunk_text AS chunkText, c.source_file AS sourceFile, c.chunk_index AS chunkIndex,"
            + " (c.embedding <=> CAST(:queryEmbedding AS vector)) AS distance"
            + " FROM kb_chunks c JOIN knowledge_bases kb ON kb.id = c.knowledge_base_id"
            + " WHERE c.conversation_id = :conversationId AND c.agent_id = :agentId AND kb.status = 'ready'"
            + " ORDER BY distance LIMIT :limit",
            nativeQuery = true)
    List<RetrievedChunk> findNearestAttachmentChunks(
            @Param("conversationId") UUID conversationId,
            @Param("agentId") UUID agentId,
            @Param("queryEmbedding") String queryEmbedding,
            @Param("limit") int limit);

    // K5: metadata cua cac doan vua truy hoi (man hinh thu truy hoi). Ghep o Java theo tep + so doan + md5 noi dung
    // (tep trung ten van phan biet duoc). Loc agent_id, khong lay tep dinh kem hoi thoai (tenant isolation).
    @Query(value = "SELECT c.source_file AS sourceFile, c.chunk_index AS chunkIndex, md5(c.chunk_text) AS textHash,"
            + " c.context_prefix AS contextPrefix, CAST(c.chunk_metadata -> 'heading_path' AS text) AS headingPath,"
            + " c.start_char AS startChar, c.end_char AS endChar"
            + " FROM kb_chunks c WHERE c.agent_id = :agentId AND c.conversation_id IS NULL"
            + " AND c.chunk_index IN (:indexes) AND c.source_file IN (:files)",
            nativeQuery = true)
    List<ChunkMetadata> findChunkMetadata(
            @Param("agentId") UUID agentId,
            @Param("indexes") java.util.Collection<Integer> indexes,
            @Param("files") java.util.Collection<String> files);

    interface ChunkMetadata {
        String getSourceFile();

        Integer getChunkIndex();

        String getTextHash();

        String getContextPrefix();

        /** Mang JSON heading_path, vd. ["Chuong II", "Dieu 11. ..."]; null neu khong co. */
        String getHeadingPath();

        Integer getStartChar();

        Integer getEndChar();
    }

    interface RetrievedChunk {
        String getChunkText();

        String getSourceFile();

        Integer getChunkIndex();

        Double getDistance();
    }

    /** K2a: doan tim bang BM25; distance van la cosine, score la diem BM25. */
    interface LexicalChunk extends RetrievedChunk {
        Double getScore();
    }
}
