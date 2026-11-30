package com.conduit.backendgateway.domain;

import com.conduit.backendgateway.domain.enums.AgentStatus;
import com.conduit.backendgateway.domain.enums.AgentType;
import com.conduit.backendgateway.domain.rag.RagConfig;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;
import org.hibernate.annotations.CreationTimestamp;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.annotations.UpdateTimestamp;
import org.hibernate.type.SqlTypes;

@Entity
@Table(name = "agents")
@Getter
@Setter
@NoArgsConstructor
public class Agent {

    @Id
    @GeneratedValue(strategy = GenerationType.UUID)
    private UUID id;

    @Column(name = "creator_id", nullable = false)
    private UUID creatorId;

    @Column(nullable = false)
    private String title;

    private String introduction;

    // System prompt rieng (D8). Chi tra ve cho chu agent va admin - xem AgentResponse.
    private String instructions;

    @Enumerated(EnumType.STRING)
    @JdbcTypeCode(SqlTypes.NAMED_ENUM)
    @Column(name = "agent_type", columnDefinition = "agent_type", nullable = false)
    private AgentType agentType = AgentType.text;

    @Column(name = "price_vnd", nullable = false)
    private Integer priceVnd = 0;

    @Column(name = "default_credit_granted", nullable = false)
    private Integer defaultCreditGranted = 0;

    @Enumerated(EnumType.STRING)
    @JdbcTypeCode(SqlTypes.NAMED_ENUM)
    @Column(name = "status", columnDefinition = "agent_status", nullable = false)
    private AgentStatus status = AgentStatus.draft;

    @Column(name = "reject_reason")
    private String rejectReason;

    // Cau hinh RAG (TASK-79, Flyway V4). NULL = khong dung RAG. Chi doc/ghi qua
    // AgentRagConfigService (chu agent hoac admin); KHONG dua vao AgentResponse cong khai.
    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "rag_config", columnDefinition = "jsonb")
    private RagConfig ragConfig;

    @CreationTimestamp
    @Column(name = "created_at", nullable = false, updatable = false)
    private Instant createdAt;

    @UpdateTimestamp
    @Column(name = "updated_at", nullable = false)
    private Instant updatedAt;
}
