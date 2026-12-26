package com.conduit.backendgateway.rag;

import com.conduit.backendgateway.adapter.ChatTurn;
import com.conduit.backendgateway.domain.rag.RagConfig;
import com.conduit.backendgateway.repository.KnowledgeBaseRepository.RetrievedChunk;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

/**
 * Trang thai di xuyen cac module cua pipeline RAG (D21 (c)): moi {@link PipelineStepHandler} doc va ghi
 * trang thai nay theo thu tu creator da xep. Doi tuong dung cho MOT luot hoi, khong chia se giua cac luot.
 *
 * <p>Hop dong (docs/tasks/2026-12-07/tasks.md muc 2.4): {@code memories} la cac muc bo nho dai han (van ban)
 * do module {@code recall_memory} dien, module {@code build_context} dua vao khung ngu canh.
 */
public final class PipelineState {

    private final UUID agentId;
    private final RagConfig config;
    private final String question;
    private final List<ChatTurn> history;
    // K2/K3: nguoi hoi va hoi thoai (null khi pipeline chay ngoai chat, vd. thu truy hoi cua creator). Lay tu
    // hoi thoai DA kiem quyen o ChatService (getOwned), khong bao gio tu noi dung nguoi dung gui.
    private final UUID userId;
    private final UUID conversationId;

    private String query;
    private String language;
    private String languageHint;
    private List<RetrievedChunk> chunks = List.of();
    private List<String> memories = new ArrayList<>();
    private String referenceContext;
    private Boolean grounded;
    private boolean callLlm = true;
    private boolean relevanceFiltered;
    private boolean bm25;
    private boolean bm25Metadata;
    private List<RetrievedChunk> filteredOut = List.of();
    private final java.util.Map<String, Double> cosineByKey = new java.util.HashMap<>();
    private final java.util.Set<String> graphKeys = new java.util.HashSet<>();

    public PipelineState(UUID agentId, RagConfig config, String question, List<ChatTurn> history) {
        this(agentId, config, question, history, null, null);
    }

    public PipelineState(UUID agentId, RagConfig config, String question, List<ChatTurn> history,
            UUID userId, UUID conversationId) {
        this.userId = userId;
        this.conversationId = conversationId;
        this.agentId = agentId;
        this.config = config;
        this.question = question;
        this.query = question;
        this.history = history == null ? List.of() : List.copyOf(history);
    }

    public UUID agentId() {
        return agentId;
    }

    /** Nguoi dang hoi (chu hoi thoai); null ngoai luong chat. */
    public UUID userId() {
        return userId;
    }

    /** Hoi thoai dang chat; null ngoai luong chat. Nguon file dinh kem (K3) chi doc file cua DUNG hoi thoai nay. */
    public UUID conversationId() {
        return conversationId;
    }

    /** Cau hinh RAG cua agent; null khi agent chua co cau hinh. */
    public RagConfig config() {
        return config;
    }

    /** Cau hoi goc cua nguoi dung (khong doi). */
    public String question() {
        return question;
    }

    /** Lich su hoi thoai TRUOC cau hoi nay (khong gom cau hoi hien tai); rong neu chua co. */
    public List<ChatTurn> history() {
        return history;
    }

    /** Truy van dung de tim kiem: ban dau la cau hoi goc, rewrite_query co the viet lai. */
    public String query() {
        return query;
    }

    public void setQuery(String query) {
        this.query = query;
    }

    /** Ma ngon ngu ("vi", "en") do detect_language dat, null neu chua biet. */
    public String language() {
        return language;
    }

    public void setLanguage(String language) {
        this.language = language;
    }

    /** Cau huong dan ngon ngu tra loi, them vao system prompt; null neu khong co. */
    public String languageHint() {
        return languageHint;
    }

    public void setLanguageHint(String languageHint) {
        this.languageHint = languageHint;
    }

    public List<RetrievedChunk> chunks() {
        return chunks;
    }

    public void setChunks(List<RetrievedChunk> chunks) {
        this.chunks = chunks == null ? List.of() : chunks;
    }

    public List<String> memories() {
        return memories;
    }

    public void setMemories(List<String> memories) {
        this.memories = memories == null ? new ArrayList<>() : memories;
    }

    /** Khung ngu canh tham khao do build_context tao; null = khong chen luot ngu canh nao. */
    public String referenceContext() {
        return referenceContext;
    }

    public void setReferenceContext(String referenceContext) {
        this.referenceContext = referenceContext;
    }

    /** Cau tra loi co dua tren tai lieu khong (null = chua xac dinh). Dung cho nhan "Ngoai tai lieu" (H2). */
    public Boolean grounded() {
        return grounded;
    }

    public void setGrounded(Boolean grounded) {
        this.grounded = grounded;
    }

    /** true khi filter_relevance da chay voi mot nguong (de build_context biet "rong" nghia la "khong lien quan"). */
    public boolean relevanceFiltered() {
        return relevanceFiltered;
    }

    public void setRelevanceFiltered(boolean relevanceFiltered) {
        this.relevanceFiltered = relevanceFiltered;
    }

    /** Cac doan bi filter_relevance loai, gan nhat truoc (build_context co the dua toi da 2 doan vao nhu tham khao yeu). */
    public List<RetrievedChunk> filteredOut() {
        return filteredOut;
    }

    public void setFilteredOut(List<RetrievedChunk> filteredOut) {
        this.filteredOut = filteredOut == null ? List.of() : filteredOut;
    }

    /**
     * Khoa doan dung chung giua cac nguon: (file, so doan). File nguoi dung dinh kem (K3) co tien to rieng: ten file
     * do nguoi dung dat, co the trung ten file cua agent, khong duoc lay nham khoang cach cosine cua nhau.
     */
    public static String key(RetrievedChunk c) {
        return (c instanceof AttachmentChunk ? "attachment:" : "") + c.getSourceFile() + "\0" + c.getChunkIndex();
    }

    /**
     * Khoang cach COSINE that cua cac doan do phia vector tra ve (theo {@link #key}). Can vi trong kho lai khoang
     * cach cua doan sau khi gop la diem RRF, khong so voi nguong cosine duoc.
     */
    public java.util.Map<String, Double> cosineByKey() {
        return cosineByKey;
    }

    /** Doan do phia graph tim thay (khop thuc the): coi la lien quan, khong ap nguong cosine. */
    public java.util.Set<String> graphKeys() {
        return graphKeys;
    }

    /** K2a: retrieve dat {@code bm25 = true} - kho vector tim lai vector + BM25 (RRF). */
    public boolean bm25() {
        return bm25;
    }

    public void setBm25(boolean bm25) {
        this.bm25 = bm25;
    }

    /** K2b: retrieve dat {@code bm25_metadata = true} - nhanh BM25 tim tren tien to metadata + noi dung. */
    public boolean bm25Metadata() {
        return bm25Metadata;
    }

    public void setBm25Metadata(boolean bm25Metadata) {
        this.bm25Metadata = bm25Metadata;
    }

    /** false khi call_llm tat: ChatService khong goi nha cung cap, chi tra nguon cac doan tim duoc. */
    public boolean callLlm() {
        return callLlm;
    }

    public void setCallLlm(boolean callLlm) {
        this.callLlm = callLlm;
    }
}
