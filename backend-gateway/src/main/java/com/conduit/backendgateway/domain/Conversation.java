package com.conduit.backendgateway.domain;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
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
import org.hibernate.annotations.UpdateTimestamp;

@Entity
@Table(name = "conversations")
@Getter
@Setter
@NoArgsConstructor
public class Conversation {

    @Id
    @GeneratedValue(strategy = GenerationType.UUID)
    private UUID id;

    @Column(name = "user_id", nullable = false)
    private UUID userId;

    @Column(name = "agent_id", nullable = false)
    private UUID agentId;

    private String title;

    // K1 (V10): tom tat cuon chieu phan hoi thoai ngoai cua so gan nhat. CHI ghi bang
    // ConversationRepository.updateSummary (cap nhat co dieu kien, chay nen) - insertable/updatable=false de mot
    // lan save() entity cu o noi khac khong ghi de tom tat moi.
    @Column(name = "summary", insertable = false, updatable = false)
    private String summary;

    @Column(name = "summary_upto", insertable = false, updatable = false)
    private Instant summaryUpto;

    @CreationTimestamp
    @Column(name = "created_at", nullable = false, updatable = false)
    private Instant createdAt;

    @UpdateTimestamp
    @Column(name = "updated_at", nullable = false)
    private Instant updatedAt;
}
