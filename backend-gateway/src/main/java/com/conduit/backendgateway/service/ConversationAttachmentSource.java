package com.conduit.backendgateway.service;

import com.conduit.backendgateway.rag.AiServiceClient;
import com.conduit.backendgateway.rag.AttachmentChunk;
import com.conduit.backendgateway.rag.PipelineState;
import com.conduit.backendgateway.rag.QueryEmbedding;
import com.conduit.backendgateway.rag.RetrievalSource;
import com.conduit.backendgateway.repository.KnowledgeBaseRepository;
import com.conduit.backendgateway.repository.KnowledgeBaseRepository.RetrievedChunk;
import java.util.List;
import java.util.UUID;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

/**
 * K3: nguon truy hoi cho module {@code retrieve} - file nguoi dung dinh kem trong hoi thoai dang chat.
 *
 * <p>Co lap tenant (CLAUDE.md muc 7): chi doc doan co {@code conversation_id} = hoi thoai cua {@link PipelineState},
 * ma ChatService lay tu hoi thoai DA kiem chu so huu (getOwned). Pipeline chay ngoai chat (thu truy hoi cua creator)
 * khong co hoi thoai -> nguon nay tra rong, nen creator khong bao gio thay file cua nguoi mua.
 *
 * <p>Chi phi: chi goi embedding khi hoi thoai co file san sang. Khi co, cau hoi duoc embedding them mot lan cho
 * nguon nay (nguon cua agent tu embedding rieng) - text-embedding-3-small, khoang vai chuc token, chi ghi log.
 */
@Component
public class ConversationAttachmentSource implements RetrievalSource {

    private static final Logger log = LoggerFactory.getLogger(ConversationAttachmentSource.class);

    private final KnowledgeBaseRepository knowledgeBaseRepository;
    private final AiServiceClient aiServiceClient;

    public ConversationAttachmentSource(KnowledgeBaseRepository knowledgeBaseRepository,
            AiServiceClient aiServiceClient) {
        this.knowledgeBaseRepository = knowledgeBaseRepository;
        this.aiServiceClient = aiServiceClient;
    }

    @Override
    public List<RetrievedChunk> retrieve(PipelineState state, int limit) {
        UUID conversationId = state.conversationId();
        String query = state.query();
        if (conversationId == null || state.agentId() == null || query == null || query.isBlank() || limit <= 0) {
            return List.of();
        }
        try {
            if (!knowledgeBaseRepository.hasReadyAttachmentChunks(conversationId)) {
                return List.of();
            }
            QueryEmbedding embedding = aiServiceClient.embedQuery(query);
            if (embedding == null || embedding.embedding() == null
                    || embedding.embedding().size() != KnowledgeBaseIngestionService.EMBEDDING_DIMENSIONS) {
                throw new IllegalStateException("ai-service returned an invalid query embedding");
            }
            List<RetrievedChunk> chunks = knowledgeBaseRepository.findNearestAttachmentChunks(conversationId,
                    state.agentId(), KnowledgeBaseIngestionService.toVectorLiteral(embedding.embedding()), limit);
            log.info("RAG attachment retrieval: conversation={} chunks={} prompt_tokens={} distances={}",
                    conversationId, chunks.size(), embedding.promptTokens(),
                    chunks.stream().map(RetrievedChunk::getDistance).toList());
            return chunks.stream().<RetrievedChunk>map(AttachmentChunk::of).toList();
        } catch (RuntimeException e) {
            log.warn("RAG attachment retrieval failed, ignored: conversation={}", conversationId, e);
            return List.of();
        }
    }

    @Override
    public boolean hasContent(PipelineState state) {
        return hasReadyAttachments(state.conversationId());
    }

    /** Hoi thoai co file dinh kem da san sang (dung de biet "rong" la "khong lien quan" chu khong phai "khong co file"). */
    public boolean hasReadyAttachments(UUID conversationId) {
        try {
            return conversationId != null && knowledgeBaseRepository.hasReadyAttachmentChunks(conversationId);
        } catch (RuntimeException e) {
            log.warn("RAG hasReadyAttachments failed for conversation={}", conversationId, e);
            return false;
        }
    }
}
