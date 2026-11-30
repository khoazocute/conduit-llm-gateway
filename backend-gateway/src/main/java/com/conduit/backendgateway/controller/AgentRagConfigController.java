package com.conduit.backendgateway.controller;

import com.conduit.backendgateway.dto.agent.RagConfigRequest;
import com.conduit.backendgateway.dto.agent.RagConfigResponse;
import com.conduit.backendgateway.security.UserPrincipal;
import com.conduit.backendgateway.service.AgentRagConfigService;
import jakarta.validation.Valid;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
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

    public AgentRagConfigController(AgentRagConfigService ragConfigService) {
        this.ragConfigService = ragConfigService;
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
}
