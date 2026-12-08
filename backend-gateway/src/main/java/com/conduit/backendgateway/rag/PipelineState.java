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

    private String query;
    private String language;
    private String languageHint;
    private List<RetrievedChunk> chunks = List.of();
    private List<String> memories = new ArrayList<>();
    private String referenceContext;
    private Boolean grounded;
    private boolean callLlm = true;
    private boolean relevanceFiltered;
    private List<RetrievedChunk> filteredOut = List.of();

    public PipelineState(UUID agentId, RagConfig config, String question, List<ChatTurn> history) {
        this.agentId = agentId;
        this.config = config;
        this.question = question;
        this.query = question;
        this.history = history == null ? List.of() : List.copyOf(history);
    }

    public UUID agentId() {
        return agentId;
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

    /** false khi call_llm tat: ChatService khong goi nha cung cap, chi tra nguon cac doan tim duoc. */
    public boolean callLlm() {
        return callLlm;
    }

    public void setCallLlm(boolean callLlm) {
        this.callLlm = callLlm;
    }
}
