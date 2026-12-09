package com.conduit.backendgateway.controller;

import com.conduit.backendgateway.dto.memory.MemoryResponse;
import com.conduit.backendgateway.security.UserPrincipal;
import com.conduit.backendgateway.service.UserMemoryService;
import java.util.List;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

/**
 * K2 (tag "Conversations & Chat"): "Agent nho gi ve ban". Nguoi dung CHI xem/xoa bo nho cua CHINH MINH voi agent
 * {agentId}: user_id luon lay tu JWT, khong co tham so nao chon nguoi dung khac. Creator cua agent cung khong xem
 * duoc bo nho cua nguoi mua.
 */
@RestController
public class MemoryController {

    private final UserMemoryService userMemoryService;

    public MemoryController(UserMemoryService userMemoryService) {
        this.userMemoryService = userMemoryService;
    }

    @GetMapping("/agents/{agentId}/memories")
    public List<MemoryResponse> list(@AuthenticationPrincipal UserPrincipal principal, @PathVariable UUID agentId) {
        return userMemoryService.list(principal.getId(), agentId).stream().map(MemoryResponse::from).toList();
    }

    @DeleteMapping("/agents/{agentId}/memories")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void deleteAll(@AuthenticationPrincipal UserPrincipal principal, @PathVariable UUID agentId) {
        userMemoryService.deleteAll(principal.getId(), agentId);
    }

    // 404 khi muc khong ton tai HOAC khong phai cua nguoi dang dang nhap voi agent nay.
    @DeleteMapping("/agents/{agentId}/memories/{memoryId}")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void delete(
            @AuthenticationPrincipal UserPrincipal principal, @PathVariable UUID agentId, @PathVariable UUID memoryId) {
        userMemoryService.delete(principal.getId(), agentId, memoryId);
    }
}
