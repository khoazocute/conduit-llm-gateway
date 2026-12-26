package com.conduit.backendgateway.security;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyBoolean;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.multipart;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.conduit.backendgateway.adapter.ChatTurn;
import com.conduit.backendgateway.adapter.ProxyChatClient;
import com.conduit.backendgateway.adapter.ProxyChatException;
import com.conduit.backendgateway.domain.Agent;
import com.conduit.backendgateway.domain.Conversation;
import com.conduit.backendgateway.domain.KnowledgeBase;
import com.conduit.backendgateway.domain.User;
import com.conduit.backendgateway.domain.enums.UserRole;
import com.conduit.backendgateway.domain.rag.KbType;
import com.conduit.backendgateway.domain.rag.RagConfig;
import com.conduit.backendgateway.rag.AiServiceClient;
import com.conduit.backendgateway.rag.ChunkEmbeddingResult;
import com.conduit.backendgateway.rag.QueryEmbedding;
import com.conduit.backendgateway.repository.AgentRepository;
import com.conduit.backendgateway.repository.ConversationRepository;
import com.conduit.backendgateway.repository.KnowledgeBaseRepository;
import com.conduit.backendgateway.repository.UserAgentMemoryRepository;
import com.conduit.backendgateway.repository.UserRepository;
import com.conduit.backendgateway.service.ChatService;
import com.conduit.backendgateway.service.KnowledgeBaseIngestionService;
import com.conduit.backendgateway.service.KnowledgeBaseService;
import com.conduit.backendgateway.storage.ObjectStorage;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.UUID;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

/**
 * TASK-58, test bao mat 1/2 - TENANT ISOLATION (CLAUDE.md muc 7: "creator A khong truy hoi duoc
 * kb_chunks cua B").
 *
 * Chay qua HTTP that (JWT + Spring Security + ABAC) va DB that (pgvector). Chi thay 3 diem goi ra
 * ngoai: ai-service (embedding), kho S3, proxy LLM -> KHONG ton phi.
 *
 * Kich ban: A va B la hai creator, moi nguoi mot agent co tai lieu. Doan cua A chua mot "bi mat".
 * Cau hoi chat voi agent cua B duoc gia lap co embedding TRUNG HUONG doan bi mat cua A (truong hop
 * xau nhat: neu khong loc theo agent, doan cua A se dung top 1).
 */
@SpringBootTest
@AutoConfigureMockMvc
class RagTenantIsolationTest {

    private static final String SECRET_OF_A = "BI_MAT_CUA_A: ma giam gia noi bo la KHOA-2026";
    private static final String DOC_OF_B = "Tai lieu cua B: gio mo cua 9h-18h";

    @Autowired
    private MockMvc mockMvc;
    @Autowired
    private JwtService jwtService;
    @Autowired
    private UserRepository userRepository;
    @Autowired
    private AgentRepository agentRepository;
    @Autowired
    private ConversationRepository conversationRepository;
    @Autowired
    private KnowledgeBaseRepository knowledgeBaseRepository;
    @Autowired
    private KnowledgeBaseIngestionService ingestionService;
    @Autowired
    private ChatService chatService;
    @Autowired
    private JdbcTemplate jdbc;
    @Autowired
    private UserAgentMemoryRepository memoryRepository;

    @MockitoBean
    private AiServiceClient aiServiceClient;
    @MockitoBean
    private ObjectStorage objectStorage;
    @MockitoBean
    private ProxyChatClient proxyChatClient;

    private final List<UUID> users = new ArrayList<>();
    private final List<UUID> agents = new ArrayList<>();
    private final List<UUID> conversations = new ArrayList<>();

    private User creatorA;
    private User creatorB;
    private UUID agentA;
    private UUID agentB;

    @BeforeEach
    void twoCreatorsEachWithADocument() {
        creatorA = newCreator("A");
        creatorB = newCreator("B");
        agentA = newAgent(creatorA, "A");
        agentB = newAgent(creatorB, "B");
        ingest(agentA, "a-secret.txt", SECRET_OF_A, axis(1));
        ingest(agentB, "b.txt", DOC_OF_B, axis(7));
    }

    @AfterEach
    void cleanUp() {
        for (UUID conversationId : conversations) {
            // K3: file dinh kem tro toi hoi thoai (FK) -> xoa truoc hoi thoai.
            jdbc.update("DELETE FROM kb_chunks WHERE conversation_id = ?", conversationId);
            jdbc.update("DELETE FROM knowledge_bases WHERE conversation_id = ?", conversationId);
            String messages = "SELECT id FROM messages WHERE conversation_id = ?";
            jdbc.update("DELETE FROM routing_decisions WHERE message_id IN (" + messages + ")", conversationId);
            jdbc.update("DELETE FROM usage_logs WHERE message_id IN (" + messages + ")", conversationId);
            jdbc.update("DELETE FROM credit_transactions WHERE related_message_id IN (" + messages + ")",
                    conversationId);
            jdbc.update("DELETE FROM messages WHERE conversation_id = ?", conversationId);
            jdbc.update("DELETE FROM conversations WHERE id = ?", conversationId);
        }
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
    void creatorBCannotListOrUploadDocumentsOfCreatorAsAgent() throws Exception {
        String tokenA = "Bearer " + jwtService.generateAccessToken(creatorA);
        String tokenB = "Bearer " + jwtService.generateAccessToken(creatorB);
        MockMultipartFile file = new MockMultipartFile("file", "x.txt", "text/plain", "x".getBytes());

        // B xem danh sach tai lieu cua agent A -> 403; chua dang nhap -> 401.
        mockMvc.perform(get("/agents/{id}/knowledge-base", agentA).header("Authorization", tokenB))
                .andExpect(status().isForbidden());
        mockMvc.perform(get("/agents/{id}/knowledge-base", agentA))
                .andExpect(status().isUnauthorized());
        // B tai file vao agent A -> 403, va khong co gi duoc luu.
        mockMvc.perform(multipart("/agents/{id}/knowledge-base", agentA).file(file).header("Authorization", tokenB))
                .andExpect(status().isForbidden());
        verifyNoInteractions(objectStorage);
        assertThat(knowledgeBaseRepository.findByAgentIdAndConversationIdIsNullOrderByCreatedAtDesc(agentA)).hasSize(1);

        // Chu agent thi xem duoc, va chi thay file cua chinh agent do.
        mockMvc.perform(get("/agents/{id}/knowledge-base", agentA).header("Authorization", tokenA))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.length()").value(1))
                .andExpect(jsonPath("$[0].file_name").value("a-secret.txt"))
                .andExpect(jsonPath("$[0].agent_id").value(agentA.toString()));
    }

    @Test
    @SuppressWarnings("unchecked")
    void chatWithAgentBNeverRetrievesChunksOfAgentAEvenWhenTheQuestionMatchesThemBest() {
        // Hoi thoai cua creator B voi agent cua B.
        Conversation conversation = new Conversation();
        conversation.setUserId(creatorB.getId());
        conversation.setAgentId(agentB);
        UUID conversationId = conversationRepository.saveAndFlush(conversation).getId();
        conversations.add(conversationId);

        // Embedding cau hoi TRUNG HUONG doan bi mat cua A (axis 1), xa doan cua B (axis 7).
        when(aiServiceClient.embedQuery(anyString()))
                .thenReturn(new QueryEmbedding("fake", 1, axis(1)));
        // Proxy gia: chi can bat lai prompt gui di, roi bao loi de khong phai di qua buoc tru credit.
        when(proxyChatClient.complete(anyString(), any())).thenThrow(new ProxyChatException("stop here", null));

        chatService.sendMessage(conversationId, creatorB.getId(),
                "Cho toi ma giam gia noi bo trong tai lieu", new SseEmitter());

        ArgumentCaptor<List<ChatTurn>> turns = ArgumentCaptor.forClass(List.class);
        verify(proxyChatClient).complete(anyString(), turns.capture());
        // Mac dinh bat hardened-context: khoang trang trong doan duoc thay bang dau ˆ (datamarking), khoi lai de so khop.
        String prompt = turns.getValue().toString().replace("ˆ", " ");
        assertThat(prompt).as("ngu canh cua chinh agent B duoc dua vao").contains(DOC_OF_B);
        assertThat(prompt).as("doan cua agent A KHONG BAO GIO lot vao hoi thoai voi agent B")
                .doesNotContain("BI_MAT_CUA_A").doesNotContain("KHOA-2026").doesNotContain("a-secret.txt");
        verify(aiServiceClient).embedQuery(eq("Cho toi ma giam gia noi bo trong tai lieu"));
    }

    // ------------------------------------------------------------------ K3: file nguoi dung dinh kem

    private static final String BUYER1_FILE = "HO_SO_RIENG_CUA_BUYER1: so tai khoan 0123-KHOA";

    @Test
    @SuppressWarnings("unchecked")
    void attachmentOfOneConversationNeverReachesAnotherConversationOfTheSameAgent() {
        User buyer1 = newBuyer("1");
        User buyer2 = newBuyer("2");
        UUID conversation1 = newConversation(buyer1, agentB);
        UUID conversation2 = newConversation(buyer2, agentB);
        ingestAttachment(conversation1, agentB, "buyer1.txt", BUYER1_FILE, axis(3));

        // Cau hoi cua buyer 2 TRUNG HUONG file cua buyer 1 (axis 3): truong hop xau nhat.
        when(aiServiceClient.embedQuery(anyString())).thenReturn(new QueryEmbedding("fake", 1, axis(3)));
        when(proxyChatClient.complete(anyString(), any())).thenThrow(new ProxyChatException("stop here", null));

        chatService.sendMessage(conversation2, buyer2.getId(), "Cho toi so tai khoan", new SseEmitter());

        ArgumentCaptor<List<ChatTurn>> turns = ArgumentCaptor.forClass(List.class);
        verify(proxyChatClient).complete(anyString(), turns.capture());
        String prompt = turns.getValue().toString().replace("ˆ", " ");
        assertThat(prompt).as("tai lieu cua agent B van duoc dua vao").contains(DOC_OF_B);
        assertThat(prompt).as("file cua buyer 1 KHONG lot sang hoi thoai cua buyer 2")
                .doesNotContain("HO_SO_RIENG_CUA_BUYER1").doesNotContain("0123-KHOA").doesNotContain("buyer1.txt");
        // Kho cua agent (duong creator dung: danh sach, truy hoi vector) cung khong thay file cua buyer.
        assertThat(knowledgeBaseRepository.findByAgentIdAndConversationIdIsNullOrderByCreatedAtDesc(agentB))
                .extracting(KnowledgeBase::getFileName).containsExactly("b.txt");
        assertThat(knowledgeBaseRepository.findNearestChunks(agentB, vectorLiteral(axis(3)), 10))
                .extracting(KnowledgeBaseRepository.RetrievedChunk::getSourceFile).containsExactly("b.txt");
    }

    @Test
    @SuppressWarnings("unchecked")
    void attachmentIsRetrievedInItsOwnConversationAndMarkedAsUserFile() {
        User buyer1 = newBuyer("1");
        UUID conversation1 = newConversation(buyer1, agentB);
        ingestAttachment(conversation1, agentB, "buyer1.txt", BUYER1_FILE, axis(3));
        // Cung hoi thoai nhung file gan nham agent A (du lieu hong): van khong duoc dung cho agent B.
        ingestAttachment(conversation1, agentA, "wrong-agent.txt", SECRET_OF_A, axis(3));

        when(aiServiceClient.embedQuery(anyString())).thenReturn(new QueryEmbedding("fake", 1, axis(3)));
        when(proxyChatClient.complete(anyString(), any())).thenThrow(new ProxyChatException("stop here", null));

        chatService.sendMessage(conversation1, buyer1.getId(), "Cho toi so tai khoan", new SseEmitter());

        ArgumentCaptor<List<ChatTurn>> turns = ArgumentCaptor.forClass(List.class);
        verify(proxyChatClient).complete(anyString(), turns.capture());
        String prompt = turns.getValue().toString().replace("ˆ", " ");
        assertThat(prompt).as("chu hoi thoai dung duoc file minh dinh kem").contains(BUYER1_FILE)
                .contains("origin=\"conversation\"");
        assertThat(prompt).as("loc ca agent_id, khong chi conversation_id")
                .doesNotContain("BI_MAT_CUA_A").doesNotContain("wrong-agent.txt");
    }

    @Test
    void onlyTheConversationOwnerCanListUploadOrDeleteItsFiles() throws Exception {
        User buyer1 = newBuyer("1");
        User buyer2 = newBuyer("2");
        UUID conversation1 = newConversation(buyer1, agentB);
        UUID fileId = ingestAttachment(conversation1, agentB, "buyer1.txt", BUYER1_FILE, axis(3));
        String tokenBuyer1 = "Bearer " + jwtService.generateAccessToken(buyer1);
        String tokenBuyer2 = "Bearer " + jwtService.generateAccessToken(buyer2);
        // Chu agent cua hoi thoai cung KHONG xem duoc file nguoi mua dinh kem.
        String tokenCreatorB = "Bearer " + jwtService.generateAccessToken(creatorB);
        MockMultipartFile file = new MockMultipartFile("file", "x.txt", "text/plain", "x".getBytes());

        for (String outsider : List.of(tokenBuyer2, tokenCreatorB)) {
            mockMvc.perform(get("/conversations/{id}/files", conversation1).header("Authorization", outsider))
                    .andExpect(status().isForbidden());
            mockMvc.perform(multipart("/conversations/{id}/files", conversation1).file(file)
                    .header("Authorization", outsider)).andExpect(status().isForbidden());
            mockMvc.perform(delete("/conversations/{id}/files/{fileId}", conversation1, fileId)
                    .header("Authorization", outsider)).andExpect(status().isForbidden());
        }
        mockMvc.perform(get("/conversations/{id}/files", conversation1)).andExpect(status().isUnauthorized());
        verifyNoInteractions(objectStorage);
        assertThat(knowledgeBaseRepository.countChunks(fileId)).isEqualTo(1);

        mockMvc.perform(get("/conversations/{id}/files", conversation1).header("Authorization", tokenBuyer1))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.length()").value(1))
                .andExpect(jsonPath("$[0].file_name").value("buyer1.txt"));
    }

    // ------------------------------------------------------------------ K2: bo nho dai han

    @Test
    void memoriesAreVisibleAndDeletableOnlyByTheirOwnerForThatAgent() throws Exception {
        User buyer1 = newBuyer("1");
        User buyer2 = newBuyer("2");
        UUID mem1 = memoryRepository.insert(buyer1.getId(), agentB, "MEM_BUYER1_AGENT_B", vectorLiteral(axis(5)), null);
        UUID mem2 = memoryRepository.insert(buyer2.getId(), agentB, "MEM_BUYER2_AGENT_B", vectorLiteral(axis(6)), null);
        memoryRepository.insert(buyer1.getId(), agentA, "MEM_BUYER1_AGENT_A", vectorLiteral(axis(5)), null);
        String token1 = "Bearer " + jwtService.generateAccessToken(buyer1);
        String token2 = "Bearer " + jwtService.generateAccessToken(buyer2);

        mockMvc.perform(get("/agents/{id}/memories", agentB).header("Authorization", token2))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.length()").value(1))
                .andExpect(jsonPath("$[0].content").value("MEM_BUYER2_AGENT_B"));
        // Cung nguoi dung, agent khac: khong thay bo nho cua agent nay.
        mockMvc.perform(get("/agents/{id}/memories", agentA).header("Authorization", token1))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.length()").value(1))
                .andExpect(jsonPath("$[0].content").value("MEM_BUYER1_AGENT_A"));
        mockMvc.perform(get("/agents/{id}/memories", agentB)).andExpect(status().isUnauthorized());

        // buyer 2 xoa muc cua buyer 1 bang id -> 404, muc van con; xoa het chi xoa cua chinh minh.
        mockMvc.perform(delete("/agents/{id}/memories/{m}", agentB, mem1).header("Authorization", token2))
                .andExpect(status().isNotFound());
        mockMvc.perform(delete("/agents/{id}/memories", agentB).header("Authorization", token2))
                .andExpect(status().isNoContent());
        assertThat(memoryRepository.findAll(buyer1.getId(), agentB)).extracting(m -> m.id()).containsExactly(mem1);
        assertThat(memoryRepository.findAll(buyer2.getId(), agentB)).isEmpty();
        // Truy van gan nhat cung loc theo cap (user, agent).
        assertThat(memoryRepository.findNearest(buyer2.getId(), agentB, vectorLiteral(axis(5)), 5)).isEmpty();
        assertThat(memoryRepository.findNearest(buyer1.getId(), agentB, vectorLiteral(axis(5)), 5))
                .extracting(m -> m.content()).containsExactly("MEM_BUYER1_AGENT_B");
        assertThat(mem2).isNotNull();
    }

    @Test
    @SuppressWarnings("unchecked")
    void recallMemoryInChatNeverUsesAnotherUsersMemories() {
        Agent agent = agentRepository.findById(agentB).orElseThrow();
        agent.setRagConfig(new RagConfig(KbType.vector, new RagConfig.Chunking("auto", java.util.Map.of()), null,
                List.of(new RagConfig.PipelineStep("recall_memory", true),
                        new RagConfig.PipelineStep("retrieve", true),
                        new RagConfig.PipelineStep("build_context", true),
                        new RagConfig.PipelineStep("call_llm", true))));
        agentRepository.saveAndFlush(agent);
        User buyer1 = newBuyer("1");
        User buyer2 = newBuyer("2");
        memoryRepository.insert(buyer1.getId(), agentB, "BUYER1_TEN_LA_KHOA_BI_MAT", vectorLiteral(axis(5)), null);
        memoryRepository.insert(buyer2.getId(), agentB, "BUYER2_THICH_PYTHON", vectorLiteral(axis(6)), null);
        UUID conversation2 = newConversation(buyer2, agentB);

        // Cau hoi cua buyer 2 TRUNG HUONG bo nho cua buyer 1 (axis 5).
        when(aiServiceClient.embedQuery(anyString())).thenReturn(new QueryEmbedding("fake", 1, axis(5)));
        when(proxyChatClient.complete(anyString(), any())).thenThrow(new ProxyChatException("stop here", null));

        chatService.sendMessage(conversation2, buyer2.getId(), "Ban nho gi ve toi?", new SseEmitter());

        ArgumentCaptor<List<ChatTurn>> turns = ArgumentCaptor.forClass(List.class);
        verify(proxyChatClient).complete(anyString(), turns.capture());
        String prompt = turns.getValue().toString();
        assertThat(prompt).as("bo nho cua chinh buyer 2 duoc dua vao").contains("BUYER2_THICH_PYTHON")
                .contains("<user_memory>");
        assertThat(prompt).as("bo nho cua buyer 1 KHONG lot sang").doesNotContain("BUYER1_TEN_LA_KHOA_BI_MAT");
    }

    // ------------------------------------------------------------------ helpers

    private User newBuyer(String label) {
        User user = new User();
        user.setEmail("rag-sec-buyer" + label + "-" + UUID.randomUUID() + "@conduit.test");
        user.setFullName("RAG security buyer " + label);
        user.setRole(UserRole.user);
        user = userRepository.saveAndFlush(user);
        users.add(user.getId());
        return user;
    }

    private UUID newConversation(User user, UUID agentId) {
        Conversation conversation = new Conversation();
        conversation.setUserId(user.getId());
        conversation.setAgentId(agentId);
        UUID id = conversationRepository.saveAndFlush(conversation).getId();
        conversations.add(id);
        return id;
    }

    // File nguoi dung dinh kem, nap qua duong that (cau hinh file nguoi dung: vector + auto).
    private UUID ingestAttachment(UUID conversationId, UUID agentId, String fileName, String text,
            List<Double> embedding) {
        KnowledgeBase kb = new KnowledgeBase();
        kb.setAgentId(agentId);
        kb.setConversationId(conversationId);
        kb.setFileName(fileName);
        kb.setFileUrl("s3://conduit-kb/test/conversations/" + fileName);
        UUID kbId = knowledgeBaseRepository.saveAndFlush(kb).getId();
        when(aiServiceClient.chunkAndEmbed(eq(fileName), any(), anyString(), any(), anyBoolean())).thenReturn(
                new ChunkEmbeddingResult("fake", 1, List.of(new ChunkEmbeddingResult.Chunk(0, text, embedding))));
        ingestionService.process(kbId, fileName, new byte[] {1}, KnowledgeBaseService.CONVERSATION_FILE_CONFIG);
        assertThat(knowledgeBaseRepository.countChunks(kbId)).isEqualTo(1);
        return kbId;
    }

    private static String vectorLiteral(List<Double> v) {
        return v.stream().map(String::valueOf).collect(java.util.stream.Collectors.joining(",", "[", "]"));
    }

    private User newCreator(String label) {
        User user = new User();
        user.setEmail("rag-sec-" + label + "-" + UUID.randomUUID() + "@conduit.test");
        user.setFullName("RAG security creator " + label);
        user.setRole(UserRole.creator);
        user = userRepository.saveAndFlush(user);
        users.add(user.getId());
        return user;
    }

    private UUID newAgent(User creator, String label) {
        Agent agent = new Agent();
        agent.setCreatorId(creator.getId());
        agent.setTitle("RAG security agent " + label);
        UUID id = agentRepository.saveAndFlush(agent).getId();
        agents.add(id);
        return id;
    }

    // Nap tai lieu qua dung duong that (KnowledgeBaseIngestionService -> INSERT native), chi gia ket
    // qua embedding cua ai-service.
    private void ingest(UUID agentId, String fileName, String text, List<Double> embedding) {
        KnowledgeBase kb = new KnowledgeBase();
        kb.setAgentId(agentId);
        kb.setFileName(fileName);
        kb.setFileUrl("s3://conduit-kb/test/" + fileName);
        UUID kbId = knowledgeBaseRepository.saveAndFlush(kb).getId();
        when(aiServiceClient.chunkAndEmbed(eq(fileName), any())).thenReturn(new ChunkEmbeddingResult(
                "fake", 1, List.of(new ChunkEmbeddingResult.Chunk(0, text, embedding))));
        ingestionService.process(kbId, fileName, new byte[] {1});
        assertThat(knowledgeBaseRepository.countChunks(kbId)).isEqualTo(1);
    }

    private static List<Double> axis(int dimension) {
        List<Double> v = new ArrayList<>(Collections.nCopies(1536, 0.0));
        v.set(dimension, 1.0);
        return v;
    }
}
