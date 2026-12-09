package com.conduit.backendgateway.rag;

import java.util.Map;

/**
 * Mot module cua pipeline RAG (D21 (c)). {@link #name()} trung ten module trong
 * {@code RagConfigOptions.PIPELINE_STEPS}. Bean kieu nay duoc {@code RagPipeline} tu nhan va THAY module
 * dung san cung ten, nen module moi (vd. recall_memory cua bo nho dai han) chi can khai bao mot bean.
 *
 * <p>{@link #apply} chay khi module dang bat; {@code params} la tham so creator dat (da kiem o
 * AgentRagConfigService), co the rong, khong bao gio null. Loi khong nen lam hong luot chat:
 * module ngoai call_llm nen tu bat loi va giu nguyen trang thai.
 */
public interface PipelineStepHandler {

    String name();

    void apply(PipelineState state, Map<String, Object> params);
}
