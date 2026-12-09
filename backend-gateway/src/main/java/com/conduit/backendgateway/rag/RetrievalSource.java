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
}
