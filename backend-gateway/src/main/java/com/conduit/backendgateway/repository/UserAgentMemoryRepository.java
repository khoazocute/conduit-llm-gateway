package com.conduit.backendgateway.repository;

import java.sql.Timestamp;
import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.jdbc.core.namedparam.MapSqlParameterSource;
import org.springframework.jdbc.core.namedparam.NamedParameterJdbcTemplate;
import org.springframework.stereotype.Repository;

/**
 * K2 (V11): bang user_agent_memories. Khong co entity JPA vi cot vector(1536) can kieu rieng cua Hibernate (giong
 * kb_chunks); dung truy van co tham so dat ten (CLAUDE.md muc 7: khong noi chuoi). Vector truyen dang chuoi
 * pgvector '[x,y,...]' roi CAST.
 *
 * <p>MOI truy van deu loc theo CA user_id va agent_id (tenant isolation): mot muc bo nho chi thuoc mot nguoi dung
 * voi mot agent. Hai id nay luon lay tu phia server (hoi thoai da kiem chu so huu, hoac nguoi dang dang nhap).
 */
@Repository
public class UserAgentMemoryRepository {

    /** Muc bo nho tra cho nguoi dung xem (khong co embedding). */
    public record Memory(UUID id, String content, Instant createdAt, Instant updatedAt) {
    }

    /** Muc bo nho kem khoang cach cosine toi mot vector truy van. */
    public record ScoredMemory(UUID id, String content, double distance) {
    }

    private static final RowMapper<Memory> MEMORY = (rs, i) -> new Memory(
            rs.getObject("id", UUID.class), rs.getString("content"),
            toInstant(rs.getTimestamp("created_at")), toInstant(rs.getTimestamp("updated_at")));

    private static final RowMapper<ScoredMemory> SCORED = (rs, i) -> new ScoredMemory(
            rs.getObject("id", UUID.class), rs.getString("content"), rs.getDouble("distance"));

    private final NamedParameterJdbcTemplate jdbc;

    public UserAgentMemoryRepository(NamedParameterJdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public List<Memory> findAll(UUID userId, UUID agentId) {
        return jdbc.query("SELECT id, content, created_at, updated_at FROM user_agent_memories"
                + " WHERE user_id = :userId AND agent_id = :agentId ORDER BY updated_at DESC, id",
                owner(userId, agentId), MEMORY);
    }

    public long count(UUID userId, UUID agentId) {
        Long n = jdbc.queryForObject("SELECT count(*) FROM user_agent_memories"
                + " WHERE user_id = :userId AND agent_id = :agentId", owner(userId, agentId), Long.class);
        return n == null ? 0 : n;
    }

    /** {@code limit} muc gan vector nhat (khoang cach cosine, nho = gan). */
    public List<ScoredMemory> findNearest(UUID userId, UUID agentId, String embedding, int limit) {
        return jdbc.query("SELECT id, content, (embedding <=> CAST(:embedding AS vector)) AS distance"
                + " FROM user_agent_memories WHERE user_id = :userId AND agent_id = :agentId"
                + " ORDER BY distance LIMIT :limit",
                owner(userId, agentId).addValue("embedding", embedding).addValue("limit", limit), SCORED);
    }

    public UUID insert(UUID userId, UUID agentId, String content, String embedding, UUID sourceMessageId) {
        return jdbc.queryForObject("INSERT INTO user_agent_memories"
                + " (user_id, agent_id, content, embedding, source_message_id)"
                + " VALUES (:userId, :agentId, :content, CAST(:embedding AS vector), :sourceMessageId) RETURNING id",
                owner(userId, agentId).addValue("content", content).addValue("embedding", embedding)
                        .addValue("sourceMessageId", sourceMessageId), UUID.class);
    }

    /** Cap nhat muc da co (gop muc trung). Loc ca user_id/agent_id de khong bao gio sua muc cua nguoi khac. */
    public int update(UUID id, UUID userId, UUID agentId, String content, String embedding, UUID sourceMessageId) {
        return jdbc.update("UPDATE user_agent_memories SET content = :content, embedding = CAST(:embedding AS vector),"
                + " source_message_id = :sourceMessageId, updated_at = now()"
                + " WHERE id = :id AND user_id = :userId AND agent_id = :agentId",
                owner(userId, agentId).addValue("id", id).addValue("content", content)
                        .addValue("embedding", embedding).addValue("sourceMessageId", sourceMessageId));
    }

    public int delete(UUID id, UUID userId, UUID agentId) {
        return jdbc.update("DELETE FROM user_agent_memories WHERE id = :id AND user_id = :userId AND agent_id = :agentId",
                owner(userId, agentId).addValue("id", id));
    }

    public int deleteAll(UUID userId, UUID agentId) {
        return jdbc.update("DELETE FROM user_agent_memories WHERE user_id = :userId AND agent_id = :agentId",
                owner(userId, agentId));
    }

    /** Giu {@code keep} muc cap nhat gan nhat, xoa phan con lai (gioi han so muc moi cap). */
    public int trimOldest(UUID userId, UUID agentId, int keep) {
        return jdbc.update("DELETE FROM user_agent_memories WHERE id IN (SELECT id FROM user_agent_memories"
                + " WHERE user_id = :userId AND agent_id = :agentId ORDER BY updated_at DESC, id OFFSET :keep)",
                owner(userId, agentId).addValue("keep", keep));
    }

    private static MapSqlParameterSource owner(UUID userId, UUID agentId) {
        return new MapSqlParameterSource(Map.of("userId", userId, "agentId", agentId));
    }

    private static Instant toInstant(Timestamp ts) {
        return ts == null ? null : ts.toInstant();
    }
}
