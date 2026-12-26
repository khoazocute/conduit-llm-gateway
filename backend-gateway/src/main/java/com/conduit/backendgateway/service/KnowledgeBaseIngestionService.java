package com.conduit.backendgateway.service;

import com.conduit.backendgateway.domain.KnowledgeBase;
import com.conduit.backendgateway.domain.enums.KbStatus;
import com.conduit.backendgateway.rag.AiServiceClient;
import com.conduit.backendgateway.domain.rag.KbType;
import com.conduit.backendgateway.domain.rag.RagConfig;
import com.conduit.backendgateway.rag.ChunkEmbeddingResult;
import com.conduit.backendgateway.rag.ChunkingParams;
import com.conduit.backendgateway.rag.GraphIngestResult;
import com.conduit.backendgateway.repository.KnowledgeBaseRepository;
import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.util.List;
import java.util.UUID;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;

// TASK-57a, buoc chay nen sau khi upload: goi ai-service (chia doan + embedding) roi ghi kb_chunks.
// Moi loi deu dua file ve trang thai failed, khong de treo o processing.
@Service
public class KnowledgeBaseIngestionService {

    // kb_chunks.embedding la vector(1536) - text-embedding-3-small.
    static final int EMBEDDING_DIMENSIONS = 1536;
    static final String AUTO_METHOD = "auto";

    private static final Logger log = LoggerFactory.getLogger(KnowledgeBaseIngestionService.class);
    private static final ObjectMapper JSON = new ObjectMapper();

    private final KnowledgeBaseRepository knowledgeBaseRepository;
    private final AiServiceClient aiServiceClient;
    private final TransactionTemplate transactionTemplate;

    public KnowledgeBaseIngestionService(
            KnowledgeBaseRepository knowledgeBaseRepository,
            AiServiceClient aiServiceClient,
            TransactionTemplate transactionTemplate) {
        this.knowledgeBaseRepository = knowledgeBaseRepository;
        this.aiServiceClient = aiServiceClient;
        this.transactionTemplate = transactionTemplate;
    }

    public void process(UUID knowledgeBaseId, String fileName, byte[] data) {
        process(knowledgeBaseId, fileName, data, null);
    }

    // TASK-80/78: nap theo cau hinh RAG cua agent (config == null -> vector, mac dinh cua ai-service).
    // kb_type = graph -> do thi Neo4j, KHONG ghi kb_chunks. kb_type = hybrid -> CA HAI (xem processHybrid).
    public void process(UUID knowledgeBaseId, String fileName, byte[] data, RagConfig config) {
        if (config != null && config.kbType() == KbType.graph) {
            processGraph(knowledgeBaseId, fileName, data, config.chunking());
            return;
        }
        if (config != null && config.kbType() == KbType.hybrid) {
            processHybrid(knowledgeBaseId, fileName, data, config.chunking());
            return;
        }
        RagConfig.Chunking chunking = config == null ? null : config.chunking();
        try {
            ChunkEmbeddingResult result = embed(fileName, data, chunking);
            List<ChunkEmbeddingResult.Chunk> chunks = validate(result);
            String methodUsed = methodUsed(result.methodUsed(), chunking);
            writeChunksAndMarkReady(knowledgeBaseId, chunks, methodUsed);
            // Chi phi embedding hien chi ghi log (usage_logs gan voi tin nhan chat) - xem log-khoa.
            log.info("Knowledge base ready: kb={} chunks={} method={} model={} prompt_tokens={}",
                    knowledgeBaseId, chunks.size(), methodUsed, result.model(), result.promptTokens());
        } catch (RuntimeException e) {
            log.warn("Knowledge base ingestion failed: kb={}", knowledgeBaseId, e);
            markFailed(knowledgeBaseId);
        }
    }

    private ChunkEmbeddingResult embed(String fileName, byte[] data, RagConfig.Chunking chunking) {
        return chunking == null
                ? aiServiceClient.chunkAndEmbed(fileName, data)
                : aiServiceClient.chunkAndEmbed(fileName, data, chunking.method(),
                        ChunkingParams.forAiService(chunking.method(), chunking.params()),
                        ChunkingParams.metadataPrefix(chunking.params()));
    }

    // K4: chunker THAT da chay. ai-service bao method_used (auto -> structure/fixed); ban ai-service cu khong bao thi
    // lay phuong phap da gui, tru "auto" (khong biet da chon gi -> null).
    static String methodUsed(String reported, RagConfig.Chunking chunking) {
        if (reported != null) {
            return reported;
        }
        if (chunking == null || AUTO_METHOD.equals(chunking.method())) {
            return null;
        }
        return chunking.method();
    }

    // Ghi het cac doan va doi trang thai trong MOT transaction: hoac du doan + ready, hoac khong co doan nao.
    private void writeChunksAndMarkReady(
            UUID knowledgeBaseId, List<ChunkEmbeddingResult.Chunk> chunks, String methodUsed) {
        transactionTemplate.executeWithoutResult(status -> {
            for (ChunkEmbeddingResult.Chunk chunk : chunks) {
                int inserted = knowledgeBaseRepository.insertChunk(
                        knowledgeBaseId, chunk.text(), chunk.index(), toVectorLiteral(chunk.embedding()),
                        chunk.context(), metadataJson(chunk.metadata()), chunk.startChar(), chunk.endChar());
                if (inserted != 1) {
                    throw new IllegalStateException("Knowledge base row disappeared: " + knowledgeBaseId);
                }
            }
            markReady(knowledgeBaseId, methodUsed);
        });
    }

    /**
     * kb_type = hybrid: nap vao CA pgvector va Neo4j de truy hoi gop RRF. Thu tu chon de khong de du lieu mo coi:
     * (1) chia doan + embedding (chua ghi); (2) nap do thi (ai-service tu don khi loi); (3) ghi kb_chunks + ready
     * trong mot transaction. Loi o (3) -> xoa phan do thi da nap roi failed. Mot ben loi la ca file failed.
     */
    private void processHybrid(UUID knowledgeBaseId, String fileName, byte[] data, RagConfig.Chunking chunking) {
        UUID agentId = null;
        boolean graphWritten = false;
        try {
            KnowledgeBase kb = knowledgeBaseRepository.findById(knowledgeBaseId)
                    .orElseThrow(() -> new IllegalStateException("Knowledge base not found: " + knowledgeBaseId));
            agentId = kb.getAgentId();
            ChunkEmbeddingResult embedded = embed(fileName, data, chunking);
            List<ChunkEmbeddingResult.Chunk> chunks = validate(embedded);
            GraphIngestResult graph = aiServiceClient.graphIngest(fileName, data, agentId, knowledgeBaseId,
                    chunking.method(), ChunkingParams.forAiService(chunking.method(), chunking.params()));
            if (graph == null || graph.chunks() == null || graph.chunks() == 0) {
                throw new IllegalStateException("ai-service wrote no graph chunks");
            }
            graphWritten = true;
            // Hai lan goi cung van ban + cung cau hinh -> ai-service chon cung chunker (detect_structure tat dinh).
            String methodUsed = methodUsed(embedded.methodUsed(), chunking);
            if (graph.methodUsed() != null && !graph.methodUsed().equals(methodUsed)) {
                log.warn("Hybrid knowledge base chunked differently: kb={} vector={} graph={}",
                        knowledgeBaseId, methodUsed, graph.methodUsed());
            }
            writeChunksAndMarkReady(knowledgeBaseId, chunks, methodUsed);
            log.info("Hybrid knowledge base ready: kb={} vector_chunks={} graph_chunks={} entities={} relations={}"
                            + " failed_graph_chunks={} embed_tokens={} graph_prompt_tokens={} graph_completion_tokens={}",
                    knowledgeBaseId, chunks.size(), graph.chunks(), graph.entities(), graph.relations(),
                    graph.failedChunks(), embedded.promptTokens(), graph.promptTokens(), graph.completionTokens());
        } catch (RuntimeException e) {
            log.warn("Hybrid knowledge base ingestion failed: kb={}", knowledgeBaseId, e);
            if (graphWritten) {
                try {
                    aiServiceClient.graphDelete(agentId, knowledgeBaseId);
                } catch (RuntimeException cleanup) {
                    log.error("Could not remove the graph of a failed hybrid knowledge base: kb={}",
                            knowledgeBaseId, cleanup);
                }
            }
            markFailed(knowledgeBaseId);
        }
    }

    private void processGraph(UUID knowledgeBaseId, String fileName, byte[] data, RagConfig.Chunking chunking) {
        try {
            KnowledgeBase kb = knowledgeBaseRepository.findById(knowledgeBaseId)
                    .orElseThrow(() -> new IllegalStateException("Knowledge base not found: " + knowledgeBaseId));
            GraphIngestResult result = aiServiceClient.graphIngest(fileName, data, kb.getAgentId(),
                    knowledgeBaseId, chunking.method(),
                    ChunkingParams.forAiService(chunking.method(), chunking.params()));
            if (result == null || result.chunks() == null || result.chunks() == 0) {
                throw new IllegalStateException("ai-service wrote no graph chunks");
            }
            String methodUsed = methodUsed(result.methodUsed(), chunking);
            transactionTemplate.executeWithoutResult(status -> markReady(knowledgeBaseId, methodUsed));
            // Chi phi trich quan he (1 luot gpt-4o-mini moi doan) chi ghi log, giong embedding.
            log.info("Knowledge graph ready: kb={} chunks={} entities={} relations={} failed_chunks={} model={}"
                            + " prompt_tokens={} completion_tokens={}",
                    knowledgeBaseId, result.chunks(), result.entities(), result.relations(),
                    result.failedChunks(), result.model(), result.promptTokens(), result.completionTokens());
        } catch (RuntimeException e) {
            log.warn("Knowledge graph ingestion failed: kb={}", knowledgeBaseId, e);
            markFailed(knowledgeBaseId);
        }
    }

    public void markFailed(UUID knowledgeBaseId) {
        try {
            transactionTemplate.executeWithoutResult(status -> setStatus(knowledgeBaseId, KbStatus.failed));
        } catch (RuntimeException e) {
            log.error("Could not mark knowledge base failed: kb={}", knowledgeBaseId, e);
        }
    }

    private void markReady(UUID knowledgeBaseId, String methodUsed) {
        KnowledgeBase kb = knowledgeBaseRepository.findById(knowledgeBaseId)
                .orElseThrow(() -> new IllegalStateException("Knowledge base not found: " + knowledgeBaseId));
        kb.setStatus(KbStatus.ready);
        // File tai len truoc V9 (chunking_used NULL) khong co kho/cau hinh luc tai len -> de nguyen NULL.
        if (kb.getChunkingUsed() != null && methodUsed != null) {
            kb.setChunkingUsed(kb.getChunkingUsed().withMethod(methodUsed));
        }
        knowledgeBaseRepository.save(kb);
    }

    private void setStatus(UUID knowledgeBaseId, KbStatus status) {
        KnowledgeBase kb = knowledgeBaseRepository.findById(knowledgeBaseId)
                .orElseThrow(() -> new IllegalStateException("Knowledge base not found: " + knowledgeBaseId));
        kb.setStatus(status);
        knowledgeBaseRepository.save(kb);
    }

    private static List<ChunkEmbeddingResult.Chunk> validate(ChunkEmbeddingResult result) {
        if (result == null || result.chunks() == null || result.chunks().isEmpty()) {
            throw new IllegalStateException("ai-service returned no chunks");
        }
        for (ChunkEmbeddingResult.Chunk chunk : result.chunks()) {
            if (chunk.text() == null || chunk.text().isBlank()) {
                throw new IllegalStateException("ai-service returned an empty chunk");
            }
            if (chunk.embedding() == null || chunk.embedding().size() != EMBEDDING_DIMENSIONS) {
                throw new IllegalStateException("Embedding must have " + EMBEDDING_DIMENSIONS + " dimensions");
            }
        }
        return result.chunks();
    }

    // Dang van ban pgvector: [0.1,-0.2,...]
    // K2b: metadata cua doan (heading, heading_path) -> jsonb. Khong co -> NULL.
    static String metadataJson(java.util.Map<String, Object> metadata) {
        if (metadata == null || metadata.isEmpty()) {
            return null;
        }
        try {
            return JSON.writeValueAsString(metadata);
        } catch (JsonProcessingException e) {
            throw new IllegalStateException("Chunk metadata is not serializable", e);
        }
    }

    static String toVectorLiteral(List<Double> embedding) {
        StringBuilder sb = new StringBuilder(embedding.size() * 12).append('[');
        for (int i = 0; i < embedding.size(); i++) {
            Double value = embedding.get(i);
            if (value == null || !Double.isFinite(value)) {
                throw new IllegalStateException("Embedding contains a non-finite value");
            }
            if (i > 0) {
                sb.append(',');
            }
            sb.append(value);
        }
        return sb.append(']').toString();
    }
}
