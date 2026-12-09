package com.conduit.backendgateway.service;

import com.conduit.backendgateway.rag.PipelineState;
import com.conduit.backendgateway.rag.PipelineStepHandler;
import java.util.Map;
import org.springframework.stereotype.Component;

/**
 * K2: module {@code recall_memory} cua pipeline (cam vao khung M1 bang bean). Lay {@code top_k} (1-5, mac dinh 3)
 * muc bo nho dai han gan cau hoi nhat cua DUNG nguoi dang hoi voi agent nay, dat vao {@link PipelineState#memories()};
 * module build_context dua chung vao khoi "Thong tin da biet ve nguoi dung" (du lieu, khong phai chi thi).
 *
 * <p>Chi chay trong luong chat (state.userId() != null): thu truy hoi cua creator khong co nguoi dung nen khong bao
 * gio thay bo nho cua nguoi mua. Loi thi bo qua (khung pipeline bat RuntimeException va chay tiep).
 */
@Component
public class RecallMemoryStep implements PipelineStepHandler {

    static final int DEFAULT_TOP_K = 3;

    private final UserMemoryService userMemoryService;

    public RecallMemoryStep(UserMemoryService userMemoryService) {
        this.userMemoryService = userMemoryService;
    }

    @Override
    public String name() {
        return "recall_memory";
    }

    @Override
    public void apply(PipelineState state, Map<String, Object> params) {
        if (state.userId() == null) {
            return;
        }
        int k = params.get("top_k") instanceof Number n ? n.intValue() : DEFAULT_TOP_K;
        state.memories().addAll(userMemoryService.recall(state.userId(), state.agentId(), state.question(), k));
    }
}
