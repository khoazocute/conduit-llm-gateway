package com.conduit.backendgateway.domain;

import com.conduit.backendgateway.domain.enums.AnswerStatus;
import com.conduit.backendgateway.domain.enums.MessageRole;
import com.conduit.backendgateway.domain.rag.MessageSuggestions;
import com.conduit.backendgateway.domain.rag.RagSource;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;
import org.hibernate.annotations.CreationTimestamp;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;

@Entity
@Table(name = "messages")
@Getter
@Setter
@NoArgsConstructor
public class Message {

    @Id
    @GeneratedValue(strategy = GenerationType.UUID)
    private UUID id;

    @Column(name = "conversation_id", nullable = false)
    private UUID conversationId;

    @Enumerated(EnumType.STRING)
    @JdbcTypeCode(SqlTypes.NAMED_ENUM)
    @Column(name = "role", columnDefinition = "message_role", nullable = false)
    private MessageRole role;

    @Column(columnDefinition = "text")
    private String content;

    /** Null neu luot goi loi/retry khong tinh phi (CLAUDE.md muc 5). */
    @Column(name = "credit_charged")
    private Integer creditCharged;

    @Column(name = "model_used")
    private String modelUsed;

    @Column(name = "latency_ms")
    private Integer latencyMs;

    /** Nguon truy hoi RAG da dung cho cau tra loi nay (V7). Null neu khong dung RAG hoac khong co doan. */
    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "rag_sources", columnDefinition = "jsonb")
    private List<RagSource> ragSources;

    /** V8: cau tra loi co dua tren tai lieu khong (true/false), null = khong dung RAG hoac khong xac dinh. */
    @Column(name = "grounded")
    private Boolean grounded;
    // true chi nghia la co doan lien quan va model khong tu bao thieu bang chung - KHONG phai da kiem chung.

    /** V15: trang thai hop dong tra loi; null voi luot khong dung tai lieu va tin nhan cu. */
    @Enumerated(EnumType.STRING)
    @Column(name = "answer_status", length = 30)
    private AnswerStatus answerStatus;

    /** V12 (H5): goi y sau cau tu choi "tai lieu khong co thong tin"; null voi cac luot khac. */
    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "suggestions", columnDefinition = "jsonb")
    private MessageSuggestions suggestions;

    @CreationTimestamp
    @Column(name = "created_at", nullable = false, updatable = false)
    private Instant createdAt;
}
