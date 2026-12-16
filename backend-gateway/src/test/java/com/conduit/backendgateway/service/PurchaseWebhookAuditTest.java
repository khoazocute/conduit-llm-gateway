package com.conduit.backendgateway.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.conduit.backendgateway.domain.enums.WebhookResult;
import com.conduit.backendgateway.exception.InvalidWebhookSignatureException;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;

// Chay tren DB that: dong audit cua lan goi sai chu ky phai con sau khi giao dich nem exception.
// Mock repository khong bat duoc loi rollback nay.
@SpringBootTest
class PurchaseWebhookAuditTest {

    @Autowired
    private PurchaseService purchaseService;

    @Autowired
    private JdbcTemplate jdbc;

    @Test
    void rejectedSignatureIsStillAudited() {
        assertAudited("AUDIT-TEST-" + UUID.randomUUID(), false);
    }

    @Test
    void rejectedCallWithoutTransactionRefIsAuditedToo() {
        assertAudited("AUDIT-TEST-" + UUID.randomUUID(), true);
    }

    private void assertAudited(String marker, boolean omitRef) {
        String body = "{\"marker\":\"" + marker + "\"}";
        try {
            assertThatThrownBy(() -> purchaseService.handleMockWebhook(
                            body, "bad-signature", omitRef ? null : marker, "success"))
                    .isInstanceOf(InvalidWebhookSignatureException.class);

            assertThat(jdbc.queryForList(
                            "SELECT result::text FROM payment_webhook_logs WHERE raw_payload = ?", String.class, body))
                    .containsExactly(WebhookResult.invalid_signature.name());
        } finally {
            jdbc.update("DELETE FROM payment_webhook_logs WHERE raw_payload = ?", body);
        }
    }
}
