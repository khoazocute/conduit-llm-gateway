package com.conduit.backendgateway.service;

import static org.assertj.core.api.Assertions.assertThat;

import com.conduit.backendgateway.domain.Agent;
import com.conduit.backendgateway.domain.Conversation;
import com.conduit.backendgateway.domain.User;
import com.conduit.backendgateway.domain.enums.UserRole;
import com.conduit.backendgateway.repository.AgentRepository;
import com.conduit.backendgateway.repository.ConversationRepository;
import com.conduit.backendgateway.repository.UserRepository;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.UUID;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;

/** K1 (V10): ghi tom tat co dieu kien tren DB that; save() entity cu khong ghi de tom tat. Khong goi API. */
@SpringBootTest
class ConversationSummaryPersistenceTest {

    @Autowired
    private UserRepository userRepository;
    @Autowired
    private AgentRepository agentRepository;
    @Autowired
    private ConversationRepository conversationRepository;
    @Autowired
    private JdbcTemplate jdbc;

    private UUID userId;
    private UUID agentId;
    private UUID conversationId;

    @BeforeEach
    void conversation() {
        User user = new User();
        user.setEmail("k1-summary-" + UUID.randomUUID() + "@conduit.test");
        user.setFullName("K1 summary");
        user.setRole(UserRole.user);
        userId = userRepository.saveAndFlush(user).getId();
        Agent agent = new Agent();
        agent.setCreatorId(userId);
        agent.setTitle("K1 summary agent");
        agentId = agentRepository.saveAndFlush(agent).getId();
        Conversation conversation = new Conversation();
        conversation.setUserId(userId);
        conversation.setAgentId(agentId);
        conversationId = conversationRepository.saveAndFlush(conversation).getId();
    }

    @AfterEach
    void cleanUp() {
        jdbc.update("DELETE FROM conversations WHERE id = ?", conversationId);
        jdbc.update("DELETE FROM agents WHERE id = ?", agentId);
        jdbc.update("DELETE FROM users WHERE id = ?", userId);
    }

    @Test
    void summaryOnlyMovesForwardAndEntitySaveCannotOverwriteIt() {
        Instant t1 = Instant.now().truncatedTo(ChronoUnit.MICROS);
        Instant t2 = t1.plusSeconds(5);
        Conversation stale = conversationRepository.findById(conversationId).orElseThrow();
        assertThat(stale.getSummary()).isNull();

        assertThat(conversationRepository.updateSummary(conversationId, "tom tat 2", t2)).isEqualTo(1);
        // Luot tom tat cham hon (cu hon) khong ghi de; cung moc cung khong ghi lai.
        assertThat(conversationRepository.updateSummary(conversationId, "tom tat 1", t1)).isZero();
        assertThat(conversationRepository.updateSummary(conversationId, "tom tat 2 lap", t2)).isZero();

        // Entity doc TRUOC khi co tom tat, save lai (vd. doi tieu de): cot tom tat khong bi ghi NULL.
        stale.setTitle("doi tieu de");
        conversationRepository.saveAndFlush(stale);

        Conversation fresh = conversationRepository.findById(conversationId).orElseThrow();
        assertThat(fresh.getSummary()).isEqualTo("tom tat 2");
        assertThat(fresh.getSummaryUpto()).isEqualTo(t2);
        assertThat(fresh.getTitle()).isEqualTo("doi tieu de");
    }
}
