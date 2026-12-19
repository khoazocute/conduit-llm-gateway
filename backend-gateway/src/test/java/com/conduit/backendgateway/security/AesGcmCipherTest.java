package com.conduit.backendgateway.security;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

import java.util.Base64;
import org.junit.jupiter.api.Test;

class AesGcmCipherTest {

    private static final String PLAIN = "sk-test-khong-phai-key-that";

    private final AesGcmCipher cipher = new AesGcmCipher("secret-a");

    @Test
    void decryptsBackToTheOriginalAndCiphertextHidesIt() {
        String encrypted = cipher.encrypt(PLAIN);

        assertFalse(encrypted.contains(PLAIN));
        assertFalse(new String(Base64.getDecoder().decode(encrypted)).contains(PLAIN));
        assertEquals(PLAIN, cipher.decrypt(encrypted));
    }

    @Test
    void samePlaintextGivesDifferentCiphertextBecauseIvIsRandom() {
        assertNotEquals(cipher.encrypt(PLAIN), cipher.encrypt(PLAIN));
    }

    @Test
    void tamperedCiphertextIsRejected() {
        byte[] bytes = Base64.getDecoder().decode(cipher.encrypt(PLAIN));
        bytes[bytes.length - 1] ^= 1;
        String tampered = Base64.getEncoder().encodeToString(bytes);

        assertThrows(IllegalStateException.class, () -> cipher.decrypt(tampered));
    }

    @Test
    void anotherSecretCannotDecrypt() {
        String encrypted = cipher.encrypt(PLAIN);
        AesGcmCipher other = new AesGcmCipher("secret-b");

        assertThrows(IllegalStateException.class, () -> other.decrypt(encrypted));
    }
}
