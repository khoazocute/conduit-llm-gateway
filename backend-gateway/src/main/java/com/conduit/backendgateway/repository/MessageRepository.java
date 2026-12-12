package com.conduit.backendgateway.repository;

import com.conduit.backendgateway.domain.Message;
import com.conduit.backendgateway.domain.enums.MessageRole;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;

public interface MessageRepository extends JpaRepository<Message, UUID> {

    Page<Message> findByConversationId(UUID conversationId, Pageable pageable);

    // Full, unpaginated history in chronological order - needed to resend the
    // whole conversation to the LLM each time (LLM API is stateless).
    List<Message> findByConversationIdOrderByCreatedAtAsc(UUID conversationId);

    // H5: cau tra loi gan nhat (xem co dang de nghi tim web khong).
    Optional<Message> findFirstByConversationIdAndRoleOrderByCreatedAtDesc(UUID conversationId, MessageRole role);
}
