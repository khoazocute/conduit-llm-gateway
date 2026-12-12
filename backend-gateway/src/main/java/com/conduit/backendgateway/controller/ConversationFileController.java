package com.conduit.backendgateway.controller;

import com.conduit.backendgateway.dto.knowledgebase.KnowledgeBaseResponse;
import com.conduit.backendgateway.security.UserPrincipal;
import com.conduit.backendgateway.service.KnowledgeBaseService;
import java.util.List;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;

/**
 * K3 (tag "Conversations & Chat"): nguoi dung dinh kem file pdf/txt vao hoi thoai cua minh. File chi duoc truy hoi
 * trong dung hoi thoai do (RetrievalSource ConversationAttachmentSource). Chu hoi thoai moi goi duoc (403/404).
 */
@RestController
public class ConversationFileController {

    private final KnowledgeBaseService knowledgeBaseService;

    public ConversationFileController(KnowledgeBaseService knowledgeBaseService) {
        this.knowledgeBaseService = knowledgeBaseService;
    }

    // 202: file da luu, chia doan + embedding chay nen (processing -> ready/failed).
    @PostMapping(path = "/conversations/{conversationId}/files", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    @ResponseStatus(HttpStatus.ACCEPTED)
    public KnowledgeBaseResponse upload(
            @AuthenticationPrincipal UserPrincipal principal,
            @PathVariable UUID conversationId,
            @RequestParam("file") MultipartFile file) {
        return knowledgeBaseService.uploadToConversation(conversationId, principal.getId(), file);
    }

    @GetMapping("/conversations/{conversationId}/files")
    public List<KnowledgeBaseResponse> list(
            @AuthenticationPrincipal UserPrincipal principal, @PathVariable UUID conversationId) {
        return knowledgeBaseService.listConversationFiles(conversationId, principal.getId());
    }

    // 204: da xoa doan, file goc va dong knowledge_bases. 409 khi file dang processing.
    @DeleteMapping("/conversations/{conversationId}/files/{fileId}")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void delete(
            @AuthenticationPrincipal UserPrincipal principal,
            @PathVariable UUID conversationId,
            @PathVariable UUID fileId) {
        knowledgeBaseService.deleteConversationFile(conversationId, fileId, principal.getId());
    }
}
