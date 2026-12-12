package com.conduit.backendgateway.repository;

import com.conduit.backendgateway.domain.Conversation;
import java.time.Instant;
import java.util.UUID;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import org.springframework.transaction.annotation.Transactional;

public interface ConversationRepository extends JpaRepository<Conversation, UUID> {

    Page<Conversation> findByUserId(UUID userId, Pageable pageable);

    /**
     * K1: ghi tom tat moi CHI KHI no tien len (summary_upto moi > cu). Hai luot tom tat chay chong nhau thi luot
     * cham hon (tom tat cu hon) khong ghi de luot nhanh. Tra so dong cap nhat (0 = bi luot khac vuot truoc).
     */
    @Modifying(clearAutomatically = true)
    @Transactional
    @Query(value = """
            UPDATE conversations SET summary = :summary, summary_upto = :upto
            WHERE id = :id AND (summary_upto IS NULL OR summary_upto < :upto)
            """, nativeQuery = true)
    int updateSummary(@Param("id") UUID id, @Param("summary") String summary, @Param("upto") Instant upto);
}
