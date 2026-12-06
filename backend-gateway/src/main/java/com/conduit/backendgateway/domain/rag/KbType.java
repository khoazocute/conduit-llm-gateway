package com.conduit.backendgateway.domain.rag;

/**
 * Loai kho tri thuc cua agent (D21 (a)): vector DB (pgvector), graph DB (Neo4j), hoac hybrid = nap vao CA HAI
 * va gop ket qua truy hoi bang RRF (quyet dinh cua Hung 05/12/2026; TASK-82 do cho thay hybrid chua hon vector).
 */
public enum KbType {
    vector,
    graph,
    hybrid
}
