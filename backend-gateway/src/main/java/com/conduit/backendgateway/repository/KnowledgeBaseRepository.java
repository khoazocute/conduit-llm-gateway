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
                    + " (knowledge_base_id, agent_id, conversation_id, chunk_text, chunk_index, embedding, source_file)"
                    + " SELECT kb.id, kb.agent_id, kb.conversation_id, :chunkText, :chunkIndex,"
                    + " CAST(:embedding AS vector), kb.file_name FROM knowledge_bases kb WHERE kb.id = :knowledgeBaseId",
            nativeQuery = true)
    int insertChunk(
            @Param("knowledgeBaseId") UUID knowledgeBaseId,
            @Param("chunkText") String chunkText,
            @Param("chunkIndex") int chunkIndex,
            @Param("embedding") String embedding);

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

    interface RetrievedChunk {
        String getChunkText();

        String getSourceFile();

        Integer getChunkIndex();

        Double getDistance();
    }
}
