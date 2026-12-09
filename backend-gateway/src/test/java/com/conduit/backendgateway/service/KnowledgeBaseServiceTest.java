package com.conduit.backendgateway.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.doNothing;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.inOrder;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import com.conduit.backendgateway.domain.Agent;
import com.conduit.backendgateway.domain.Conversation;
import com.conduit.backendgateway.domain.KnowledgeBase;
import com.conduit.backendgateway.domain.enums.KbStatus;
import com.conduit.backendgateway.domain.rag.ChunkingUsed;
import com.conduit.backendgateway.domain.rag.KbType;
import com.conduit.backendgateway.domain.rag.RagConfig;
import com.conduit.backendgateway.dto.knowledgebase.KnowledgeBaseResponse;
import com.conduit.backendgateway.exception.ForbiddenActionException;
import com.conduit.backendgateway.exception.InvalidKnowledgeFileException;
import com.conduit.backendgateway.exception.KnowledgeFileBusyException;
import com.conduit.backendgateway.exception.KnowledgeFileDeleteException;
import com.conduit.backendgateway.rag.AiServiceClient;
import com.conduit.backendgateway.exception.ResourceNotFoundException;
import com.conduit.backendgateway.repository.AgentRepository;
import com.conduit.backendgateway.repository.KnowledgeBaseRepository;
import com.conduit.backendgateway.storage.ObjectStorage;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.RejectedExecutionException;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.mockito.InOrder;
import org.springframework.mock.web.MockMultipartFile;

/** TASK-57a: ABAC + kiem tra file khi creator tai tai lieu RAG. Khong goi API that. */
class KnowledgeBaseServiceTest {

    private static final long MAX_BYTES = 100;

    private final AgentRepository agentRepository = mock(AgentRepository.class);
    private final KnowledgeBaseRepository knowledgeBaseRepository = mock(KnowledgeBaseRepository.class);
    private final ObjectStorage objectStorage = mock(ObjectStorage.class);
    private final KnowledgeBaseIngestionService ingestionService = mock(KnowledgeBaseIngestionService.class);
    private final AiServiceClient aiServiceClient = mock(AiServiceClient.class);
    private final ConversationService conversationService = mock(ConversationService.class);
    private final List<Runnable> submitted = new ArrayList<>();

    private final UUID ownerId = UUID.randomUUID();
    private final UUID otherCreatorId = UUID.randomUUID();
    private final UUID agentId = UUID.randomUUID();
    private final UUID savedKbId = UUID.randomUUID();

    private KnowledgeBaseService service;
    private Agent agent;

    @BeforeEach
    void setUp() {
        service = new KnowledgeBaseService(agentRepository, knowledgeBaseRepository, objectStorage,
                ingestionService, aiServiceClient, conversationService, submitted::add, MAX_BYTES);
        agent = new Agent();
        agent.setId(agentId);
        agent.setCreatorId(ownerId);
        when(agentRepository.findById(agentId)).thenReturn(Optional.of(agent));
        when(objectStorage.put(anyString(), any(), anyString()))
                .thenAnswer(inv -> "s3://conduit-kb/" + inv.getArgument(0));
        when(knowledgeBaseRepository.save(any(KnowledgeBase.class))).thenAnswer(inv -> {
            KnowledgeBase kb = inv.getArgument(0);
            kb.setId(savedKbId);
            return kb;
        });
    }

    private static MockMultipartFile file(String name, String content) {
        return new MockMultipartFile("file", name, "application/octet-stream",
                content.getBytes(StandardCharsets.UTF_8));
    }

    @Test
    void ownerUploadStoresFileSavesProcessingRowAndQueuesIngestion() {
        KnowledgeBaseResponse response = service.upload(agentId, ownerId, file("Huong dan.txt", "xin chao"));

        ArgumentCaptor<String> key = ArgumentCaptor.forClass(String.class);
        verify(objectStorage).put(key.capture(), eq("xin chao".getBytes(StandardCharsets.UTF_8)),
                eq("text/plain; charset=utf-8"));
        assertThat(key.getValue()).startsWith("agents/" + agentId + "/").endsWith("/Huong_dan.txt");

        assertThat(response.id()).isEqualTo(savedKbId);
        assertThat(response.agentId()).isEqualTo(agentId);
        assertThat(response.fileName()).isEqualTo("Huong dan.txt");
        assertThat(response.fileUrl()).isEqualTo("s3://conduit-kb/" + key.getValue());
        assertThat(response.status()).isEqualTo(KbStatus.processing);

        // Chia doan + embedding chay nen, dung id vua luu.
        assertThat(submitted).hasSize(1);
        verifyNoInteractions(ingestionService);
        submitted.get(0).run();
        verify(ingestionService).process(eq(savedKbId), eq("Huong dan.txt"), any());
    }

    @Test
    void pathSentByBrowserIsStrippedFromFileName() {
        KnowledgeBaseResponse response =
                service.upload(agentId, ownerId, file("C:\\Users\\x\\docs/notes.PDF", "%PDF-1.4"));

        assertThat(response.fileName()).isEqualTo("notes.PDF");
        verify(objectStorage).put(anyString(), any(), eq("application/pdf"));
    }

    @Test
    void anotherCreatorCannotUploadToAgentTheyDoNotOwn() {
        assertThatThrownBy(() -> service.upload(agentId, otherCreatorId, file("a.txt", "x")))
                .isInstanceOf(ForbiddenActionException.class);

        verifyNoInteractions(objectStorage);
        verify(knowledgeBaseRepository, never()).save(any());
        assertThat(submitted).isEmpty();
    }

    @Test
    void anotherCreatorCannotListFilesOfAgentTheyDoNotOwn() {
        assertThatThrownBy(() -> service.list(agentId, otherCreatorId))
                .isInstanceOf(ForbiddenActionException.class);
        verify(knowledgeBaseRepository, never()).findByAgentIdAndConversationIdIsNullOrderByCreatedAtDesc(any());
    }

    @Test
    void ownerListsFilesOfOwnAgent() {
        KnowledgeBase kb = new KnowledgeBase();
        kb.setId(savedKbId);
        kb.setAgentId(agentId);
        kb.setFileName("a.txt");
        kb.setFileUrl("s3://conduit-kb/a.txt");
        kb.setStatus(KbStatus.ready);
        when(knowledgeBaseRepository.findByAgentIdAndConversationIdIsNullOrderByCreatedAtDesc(agentId)).thenReturn(List.of(kb));

        assertThat(service.list(agentId, ownerId))
                .extracting(KnowledgeBaseResponse::id, KnowledgeBaseResponse::status)
                .containsExactly(org.assertj.core.groups.Tuple.tuple(savedKbId, KbStatus.ready));
    }

    @Test
    void unknownAgentIsNotFound() {
        UUID unknown = UUID.randomUUID();
        when(agentRepository.findById(unknown)).thenReturn(Optional.empty());

        assertThatThrownBy(() -> service.upload(unknown, ownerId, file("a.txt", "x")))
                .isInstanceOf(ResourceNotFoundException.class);
    }

    @Test
    void invalidFilesAreRejectedBeforeAnythingIsStored() {
        for (MockMultipartFile bad : List.of(
                file("a.docx", "x"),
                file("noextension", "x"),
                file("", "x"),
                file("empty.txt", ""),
                file("big.txt", "x".repeat((int) MAX_BYTES + 1)))) {
            assertThatThrownBy(() -> service.upload(agentId, ownerId, bad))
                    .as(bad.getOriginalFilename())
                    .isInstanceOf(InvalidKnowledgeFileException.class);
        }
        verifyNoInteractions(objectStorage);
        verify(knowledgeBaseRepository, never()).save(any());
    }

    @Test
    void fullIngestionQueueMarksFileFailedInsteadOfLeavingItProcessing() {
        service = new KnowledgeBaseService(agentRepository, knowledgeBaseRepository, objectStorage,
                ingestionService, aiServiceClient, conversationService, task -> {
                    throw new RejectedExecutionException("full");
                }, MAX_BYTES);

        KnowledgeBaseResponse response = service.upload(agentId, ownerId, file("a.txt", "x"));

        assertThat(response.status()).isEqualTo(KbStatus.failed);
        verify(ingestionService).markFailed(savedKbId);
    }

    // ---------------------------------------------------------------------------------------------
    // K4: chunking_used chot luc tai len, xoa file
    // ---------------------------------------------------------------------------------------------

    private static RagConfig config(KbType type, String method) {
        return new RagConfig(type, new RagConfig.Chunking(method, Map.of("chunk_size", 500)), 5, List.of());
    }

    @Test
    void uploadRecordsTheStoreAndRequestedMethodOfTheAgentConfig() {
        agent.setRagConfig(config(KbType.hybrid, "auto"));

        KnowledgeBaseResponse response = service.upload(agentId, ownerId, file("a.txt", "x"));

        assertThat(response.chunkingUsed())
                .isEqualTo(new ChunkingUsed(KbType.hybrid, "auto", null, Map.of("chunk_size", 500)));
        submitted.get(0).run();
        verify(ingestionService).process(eq(savedKbId), eq("a.txt"), any(), eq(agent.getRagConfig()));
    }

    @Test
    void uploadWithoutRagConfigRecordsTheDefaultVectorStore() {
        KnowledgeBaseResponse response = service.upload(agentId, ownerId, file("a.txt", "x"));

        assertThat(response.chunkingUsed()).isEqualTo(new ChunkingUsed(KbType.vector, null, null, Map.of()));
    }

    private KnowledgeBase storedFile(KbStatus status, ChunkingUsed chunkingUsed) {
        KnowledgeBase kb = new KnowledgeBase();
        kb.setId(savedKbId);
        kb.setAgentId(agentId);
        kb.setFileName("a.txt");
        kb.setFileUrl("s3://conduit-kb/agents/" + agentId + "/x/a.txt");
        kb.setStatus(status);
        kb.setChunkingUsed(chunkingUsed);
        when(knowledgeBaseRepository.findById(savedKbId)).thenReturn(Optional.of(kb));
        return kb;
    }

    @Test
    void deletingAVectorFileRemovesChunksThenS3ObjectThenRowAndNeverCallsTheGraph() {
        KnowledgeBase kb = storedFile(KbStatus.ready, new ChunkingUsed(KbType.vector, "auto", "structure", Map.of()));

        service.delete(agentId, savedKbId, ownerId);

        InOrder order = inOrder(knowledgeBaseRepository, objectStorage);
        order.verify(knowledgeBaseRepository).deleteChunks(savedKbId);
        order.verify(objectStorage).delete(kb.getFileUrl());
        order.verify(knowledgeBaseRepository).delete(kb);
        verifyNoInteractions(aiServiceClient);
    }

    @Test
    void deletingAHybridFileAlsoRemovesItsGraphInTheContractOrder() {
        KnowledgeBase kb = storedFile(KbStatus.ready, new ChunkingUsed(KbType.hybrid, "fixed", "fixed", Map.of()));

        service.delete(agentId, savedKbId, ownerId);

        InOrder order = inOrder(knowledgeBaseRepository, aiServiceClient, objectStorage);
        order.verify(knowledgeBaseRepository).deleteChunks(savedKbId);
        order.verify(aiServiceClient).graphDelete(agentId, savedKbId);
        order.verify(objectStorage).delete(kb.getFileUrl());
        order.verify(knowledgeBaseRepository).delete(kb);
    }

    @Test
    void theStoreRecordedAtUploadWinsOverTheCurrentConfig() {
        // Tai len luc agent la vector, sau do creator doi sang graph: file khong co gi trong Neo4j.
        agent.setRagConfig(config(KbType.graph, "fixed"));
        storedFile(KbStatus.ready, new ChunkingUsed(KbType.vector, "fixed", "fixed", Map.of()));
        service.delete(agentId, savedKbId, ownerId);
        verify(aiServiceClient, never()).graphDelete(any(), any());

        // Nguoc lai: tai len luc graph, nay la vector -> van phai don do thi.
        agent.setRagConfig(config(KbType.vector, "fixed"));
        storedFile(KbStatus.ready, new ChunkingUsed(KbType.graph, "fixed", "fixed", Map.of()));
        service.delete(agentId, savedKbId, ownerId);
        verify(aiServiceClient).graphDelete(agentId, savedKbId);
    }

    @Test
    void fileUploadedBeforeV9FallsBackToTheCurrentConfig() {
        agent.setRagConfig(config(KbType.hybrid, "fixed"));
        storedFile(KbStatus.ready, null);

        service.delete(agentId, savedKbId, ownerId);

        verify(aiServiceClient).graphDelete(agentId, savedKbId);
    }

    @Test
    void failedFilesCanBeDeleted() {
        KnowledgeBase kb = storedFile(KbStatus.failed, new ChunkingUsed(KbType.vector, null, null, Map.of()));

        service.delete(agentId, savedKbId, ownerId);

        verify(knowledgeBaseRepository).delete(kb);
    }

    @Test
    void fileStillProcessingIsConflictAndNothingIsDeleted() {
        storedFile(KbStatus.processing, new ChunkingUsed(KbType.hybrid, "auto", null, Map.of()));

        assertThatThrownBy(() -> service.delete(agentId, savedKbId, ownerId))
                .isInstanceOf(KnowledgeFileBusyException.class);

        verify(knowledgeBaseRepository, never()).deleteChunks(any());
        verify(knowledgeBaseRepository, never()).delete(any());
        verifyNoInteractions(objectStorage, aiServiceClient);
    }

    @Test
    void anotherCreatorCannotDeleteAFileOfAnAgentTheyDoNotOwn() {
        storedFile(KbStatus.ready, new ChunkingUsed(KbType.hybrid, "fixed", "fixed", Map.of()));

        assertThatThrownBy(() -> service.delete(agentId, savedKbId, otherCreatorId))
                .isInstanceOf(ForbiddenActionException.class);

        verify(knowledgeBaseRepository, never()).findById(any());
        verify(knowledgeBaseRepository, never()).deleteChunks(any());
        verifyNoInteractions(objectStorage, aiServiceClient);
    }

    @Test
    void fileOfAnotherAgentIsNotFoundEvenThroughAnAgentYouOwn() {
        // Ghep agentId CUA MINH voi kbId cua agent khac -> 404, khong xoa cheo duoc.
        KnowledgeBase kb = storedFile(KbStatus.ready, new ChunkingUsed(KbType.vector, "fixed", "fixed", Map.of()));
        kb.setAgentId(UUID.randomUUID());

        assertThatThrownBy(() -> service.delete(agentId, savedKbId, ownerId))
                .isInstanceOf(ResourceNotFoundException.class);

        verify(knowledgeBaseRepository, never()).deleteChunks(any());
        verifyNoInteractions(objectStorage, aiServiceClient);
    }

    @Test
    void buyerFileOfAConversationIsNotDeletableThroughTheAgentEndpoint() {
        KnowledgeBase kb = storedFile(KbStatus.ready, new ChunkingUsed(KbType.vector, "auto", "fixed", Map.of()));
        kb.setConversationId(UUID.randomUUID());

        assertThatThrownBy(() -> service.delete(agentId, savedKbId, ownerId))
                .isInstanceOf(ResourceNotFoundException.class);
        verify(knowledgeBaseRepository, never()).deleteChunks(any());
    }

    @Test
    void unknownFileIsNotFound() {
        when(knowledgeBaseRepository.findById(savedKbId)).thenReturn(Optional.empty());

        assertThatThrownBy(() -> service.delete(agentId, savedKbId, ownerId))
                .isInstanceOf(ResourceNotFoundException.class);
    }

    @Test
    void storageFailureKeepsTheRowSoTheCreatorCanRetry() {
        KnowledgeBase kb = storedFile(KbStatus.ready, new ChunkingUsed(KbType.hybrid, "fixed", "fixed", Map.of()));
        doThrow(new IllegalStateException("s3 down")).when(objectStorage).delete(anyString());

        assertThatThrownBy(() -> service.delete(agentId, savedKbId, ownerId))
                .isInstanceOf(KnowledgeFileDeleteException.class);
        verify(knowledgeBaseRepository).deleteChunks(savedKbId);
        verify(knowledgeBaseRepository, never()).delete(kb);

        // Bam xoa lai khi kho da song: moi buoc chay lai, dong bi xoa.
        doNothing().when(objectStorage).delete(anyString());
        service.delete(agentId, savedKbId, ownerId);
        verify(knowledgeBaseRepository).delete(kb);
    }

    @Test
    void graphFailureStopsBeforeTheS3ObjectAndTheRow() {
        KnowledgeBase kb = storedFile(KbStatus.ready, new ChunkingUsed(KbType.graph, "fixed", "fixed", Map.of()));
        doThrow(new IllegalStateException("neo4j down")).when(aiServiceClient).graphDelete(any(), any());

        assertThatThrownBy(() -> service.delete(agentId, savedKbId, ownerId))
                .isInstanceOf(KnowledgeFileDeleteException.class);
        verify(objectStorage, never()).delete(anyString());
        verify(knowledgeBaseRepository, never()).delete(kb);
    }

    // ---- K3: file nguoi dung dinh kem trong hoi thoai ----------------------------------------------------------

    private final UUID buyerId = UUID.randomUUID();
    private final UUID conversationId = UUID.randomUUID();

    private Conversation ownedConversation() {
        Conversation c = new Conversation();
        c.setId(conversationId);
        c.setUserId(buyerId);
        c.setAgentId(agentId);
        when(conversationService.getOwned(conversationId, buyerId)).thenReturn(c);
        return c;
    }

    @Test
    void conversationUploadIsScopedToConversationAndAlwaysVectorAuto() {
        ownedConversation();

        KnowledgeBaseResponse response = service.uploadToConversation(conversationId, buyerId, file("ghi chu.txt", "abc"));

        ArgumentCaptor<String> key = ArgumentCaptor.forClass(String.class);
        verify(objectStorage).put(key.capture(), any(), anyString());
        assertThat(key.getValue()).startsWith("conversations/" + conversationId + "/").endsWith("/ghi_chu.txt");
        ArgumentCaptor<KnowledgeBase> saved = ArgumentCaptor.forClass(KnowledgeBase.class);
        verify(knowledgeBaseRepository).save(saved.capture());
        assertThat(saved.getValue().getConversationId()).isEqualTo(conversationId);
        assertThat(saved.getValue().getAgentId()).isEqualTo(agentId);
        assertThat(saved.getValue().getChunkingUsed().kbType()).isEqualTo(KbType.vector);
        assertThat(saved.getValue().getChunkingUsed().requestedMethod()).isEqualTo("auto");
        assertThat(response.status()).isEqualTo(KbStatus.processing);

        // Agent graph khong anh huong: file nguoi dung van nap vector + auto.
        agent.setRagConfig(new RagConfig(KbType.graph, new RagConfig.Chunking("fixed", Map.of()), null, null));
        submitted.get(0).run();
        verify(ingestionService).process(eq(savedKbId), eq("ghi chu.txt"), any(),
                eq(KnowledgeBaseService.CONVERSATION_FILE_CONFIG));
    }

    @Test
    void conversationUploadRejectsSixthFile() {
        ownedConversation();
        when(knowledgeBaseRepository.countByConversationId(conversationId))
                .thenReturn((long) KnowledgeBaseService.MAX_CONVERSATION_FILES);

        assertThatThrownBy(() -> service.uploadToConversation(conversationId, buyerId, file("a.txt", "abc")))
                .isInstanceOf(InvalidKnowledgeFileException.class);
        verifyNoInteractions(objectStorage);
    }

    @Test
    void conversationUploadByNonOwnerIsForbiddenBeforeStoring() {
        UUID stranger = UUID.randomUUID();
        when(conversationService.getOwned(conversationId, stranger))
                .thenThrow(new ForbiddenActionException("You do not own this conversation"));

        assertThatThrownBy(() -> service.uploadToConversation(conversationId, stranger, file("a.txt", "abc")))
                .isInstanceOf(ForbiddenActionException.class);
        assertThatThrownBy(() -> service.listConversationFiles(conversationId, stranger))
                .isInstanceOf(ForbiddenActionException.class);
        verifyNoInteractions(objectStorage);
    }

    @Test
    void conversationFileDeleteOnlyInsideThatConversation() {
        ownedConversation();
        KnowledgeBase agentDoc = new KnowledgeBase();
        agentDoc.setId(UUID.randomUUID());
        agentDoc.setAgentId(agentId);
        agentDoc.setStatus(KbStatus.ready);
        when(knowledgeBaseRepository.findById(agentDoc.getId())).thenReturn(Optional.of(agentDoc));
        KnowledgeBase otherConversationFile = new KnowledgeBase();
        otherConversationFile.setId(UUID.randomUUID());
        otherConversationFile.setAgentId(agentId);
        otherConversationFile.setConversationId(UUID.randomUUID());
        otherConversationFile.setStatus(KbStatus.ready);
        when(knowledgeBaseRepository.findById(otherConversationFile.getId()))
                .thenReturn(Optional.of(otherConversationFile));

        // Tai lieu cua agent va file cua hoi thoai khac deu 404 (khong xoa cheo bang cach ghep id).
        assertThatThrownBy(() -> service.deleteConversationFile(conversationId, agentDoc.getId(), buyerId))
                .isInstanceOf(ResourceNotFoundException.class);
        assertThatThrownBy(() -> service.deleteConversationFile(conversationId, otherConversationFile.getId(), buyerId))
                .isInstanceOf(ResourceNotFoundException.class);
        verify(knowledgeBaseRepository, never()).deleteChunks(any());
    }

    @Test
    void conversationFileDeleteRemovesChunksThenS3ThenRowAnd409WhileProcessing() {
        ownedConversation();
        KnowledgeBase kb = new KnowledgeBase();
        kb.setId(UUID.randomUUID());
        kb.setAgentId(agentId);
        kb.setConversationId(conversationId);
        kb.setFileUrl("s3://conduit-kb/conversations/x/a.txt");
        kb.setStatus(KbStatus.processing);
        when(knowledgeBaseRepository.findById(kb.getId())).thenReturn(Optional.of(kb));

        assertThatThrownBy(() -> service.deleteConversationFile(conversationId, kb.getId(), buyerId))
                .isInstanceOf(KnowledgeFileBusyException.class);

        kb.setStatus(KbStatus.ready);
        service.deleteConversationFile(conversationId, kb.getId(), buyerId);
        InOrder order = inOrder(knowledgeBaseRepository, objectStorage);
        order.verify(knowledgeBaseRepository).deleteChunks(kb.getId());
        order.verify(objectStorage).delete(kb.getFileUrl());
        order.verify(knowledgeBaseRepository).delete(kb);
        verifyNoInteractions(aiServiceClient); // khong co phan do thi
    }
}
