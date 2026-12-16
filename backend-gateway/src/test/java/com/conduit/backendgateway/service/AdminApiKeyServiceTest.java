package com.conduit.backendgateway.service;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import com.conduit.backendgateway.domain.ApiKey;
import com.conduit.backendgateway.domain.enums.LlmProvider;
import com.conduit.backendgateway.dto.admin.apikey.ApiKeyResponse;
import com.conduit.backendgateway.dto.admin.apikey.CreateApiKeyRequest;
import com.conduit.backendgateway.repository.ApiKeyRepository;
import com.conduit.backendgateway.security.AesGcmCipher;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;

class AdminApiKeyServiceTest {

    @Test
    void storesOnlyTheCiphertextAndNeverReturnsTheRawKey() {
        String rawKey = "sk-test-khong-phai-key-that";
        ApiKeyRepository repository = mock(ApiKeyRepository.class);
        when(repository.saveAndFlush(any(ApiKey.class))).thenAnswer(call -> call.getArgument(0));
        AesGcmCipher cipher = new AesGcmCipher("secret-a");

        ApiKeyResponse response = new AdminApiKeyService(repository, cipher)
                .create(new CreateApiKeyRequest(LlmProvider.openai, rawKey, 1));

        ArgumentCaptor<ApiKey> saved = ArgumentCaptor.forClass(ApiKey.class);
        verify(repository).saveAndFlush(saved.capture());
        assertFalse(saved.getValue().getKeyEncrypted().contains(rawKey));
        assertEquals(rawKey, cipher.decrypt(saved.getValue().getKeyEncrypted()));
        assertFalse(response.toString().contains(rawKey));
    }
}
