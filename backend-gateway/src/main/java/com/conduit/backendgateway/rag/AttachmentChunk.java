package com.conduit.backendgateway.rag;

import com.conduit.backendgateway.repository.KnowledgeBaseRepository.RetrievedChunk;

/**
 * K3: mot doan tu file NGUOI DUNG dinh kem trong hoi thoai (khong phai tai lieu cua agent). Kieu rieng de khung ngu
 * canh, nguon trich dan va bo loc do lien quan phan biet duoc hai loai tai lieu. distance = khoang cach cosine that
 * (nguong filter_relevance hieu chinh tren cosine).
 */
public record AttachmentChunk(String chunkText, String sourceFile, Integer chunkIndex, Double distance)
        implements RetrievedChunk {

    public static AttachmentChunk of(RetrievedChunk c) {
        return new AttachmentChunk(c.getChunkText(), c.getSourceFile(), c.getChunkIndex(), c.getDistance());
    }

    @Override
    public String getChunkText() {
        return chunkText;
    }

    @Override
    public String getSourceFile() {
        return sourceFile;
    }

    @Override
    public Integer getChunkIndex() {
        return chunkIndex;
    }

    @Override
    public Double getDistance() {
        return distance;
    }
}
