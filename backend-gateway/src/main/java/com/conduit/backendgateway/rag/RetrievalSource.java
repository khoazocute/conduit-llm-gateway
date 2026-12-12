package com.conduit.backendgateway.rag;

import com.conduit.backendgateway.repository.KnowledgeBaseRepository.RetrievedChunk;
import java.util.List;

/**
 * Mot nguon truy hoi cho module {@code retrieve} (D21 (c)): kho tai lieu cua agent (vector, graph, lai) la nguon
 * dung san; bean kieu nay them nguon khac, vd. file nguoi mua dinh kem trong hoi thoai. Moi nguon tu chiu
 * trach nhiem co lap tenant (loc theo agent_id / hoi thoai cua dung nguoi hoi). Neu co nhieu nguon, module
 * {@code retrieve} gop theo khoang cach tang dan roi cat theo gioi han.
 */
public interface RetrievalSource {

    /** Toi da {@code limit} doan, gan nhat truoc; danh sach rong khi khong co gi. Khong nem loi ra ngoai. */
    List<RetrievedChunk> retrieve(PipelineState state, int limit);

    /**
     * K3: nguon nay co tai lieu san sang cho luot hoi nay khong (vd. hoi thoai co file dinh kem). Dung de phan biet
     * "khong doan nao du lien quan" voi "khong co tai lieu", va de chay pipeline cho agent chua co rag_config khi
     * nguoi dung co dinh kem file. Mac dinh false. Khong nem loi ra ngoai.
     */
    default boolean hasContent(PipelineState state) {
        return false;
    }
}
