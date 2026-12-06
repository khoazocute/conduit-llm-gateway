package com.conduit.backendgateway.controller;

import com.conduit.backendgateway.dto.agent.RagConfigRequest;
import com.conduit.backendgateway.dto.agent.RagConfigResponse;
import com.conduit.backendgateway.dto.agent.RetrievalTestRequest;
import com.conduit.backendgateway.dto.agent.RetrievalTestResponse;
import com.conduit.backendgateway.security.UserPrincipal;
import com.conduit.backendgateway.service.AgentRagConfigService;
import com.conduit.backendgateway.service.RagRetrievalTestService;
import jakarta.validation.Valid;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

/**
 * TASK-79: cau hinh RAG cua agent. SecurityConfig chi permitAll GET /agents va /agents/{id},
 * nen cac route nay bat buoc dang nhap; quyen chu agent/admin kiem trong service.
 */
@RestController
@RequestMapping("/agents/{agentId}/rag-config")
public class AgentRagConfigController {

    private final AgentRagConfigService ragConfigService;
    private final RagRetrievalTestService retrievalTestService;

    public AgentRagConfigController(
            AgentRagConfigService ragConfigService, RagRetrievalTestService retrievalTestService) {
        this.ragConfigService = ragConfigService;
        this.retrievalTestService = retrievalTestService;
    }

    @GetMapping
    public RagConfigResponse get(
            @AuthenticationPrincipal UserPrincipal principal, @PathVariable UUID agentId) {
        return ragConfigService.get(agentId, principal);
    }

    @PutMapping
    public RagConfigResponse put(
            @AuthenticationPrincipal UserPrincipal principal,
            @PathVariable UUID agentId,
            @Valid @RequestBody RagConfigRequest request) {
        return ragConfigService.put(agentId, principal, request);
    }

    @DeleteMapping
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void delete(@AuthenticationPrincipal UserPrincipal principal, @PathVariable UUID agentId) {
        ragConfigService.delete(agentId, principal);
    }

    /** Thử truy hồi: câu hỏi -> các đoạn được lấy theo cấu hình RAG của agent (không LLM, không trừ credit). */
    @PostMapping("/retrieval-test")
    public RetrievalTestResponse retrievalTest(
            @AuthenticationPrincipal UserPrincipal principal,
            @PathVariable UUID agentId,
            @Valid @RequestBody RetrievalTestRequest request) {
        return retrievalTestService.test(agentId, principal, request);
    }
}
