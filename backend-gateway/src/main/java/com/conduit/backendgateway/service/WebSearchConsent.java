package com.conduit.backendgateway.service;

import java.text.Normalizer;
import java.util.Locale;
import java.util.Set;

/**
 * H5: cau tra loi ngan dong y tim tren web ("ok", "co", "tim di") sau cau tu choi. So khop NGUYEN CAU, khong goi
 * LLM: cau dai hon hay co noi dung khac la cau hoi moi, di qua pipeline nhu thuong.
 */
final class WebSearchConsent {

    private static final Set<String> PHRASES = Set.of(
            "ok", "oke", "okay", "okie", "ok bạn", "ok nhé", "yes", "được", "đc", "được đó", "có", "có nhé", "ừ", "ừm",
            "uh", "vâng", "dạ", "dạ có", "đồng ý", "tìm đi", "ok tìm đi", "có tìm đi", "tìm giúp mình",
            "tìm giúp mình đi", "tìm trên web", "tìm trên web đi", "tìm trên mạng", "tìm trên mạng đi",
            "tìm web đi", "search đi", "search web đi");

    private WebSearchConsent() {
    }

    static boolean matches(String content) {
        if (content == null || content.length() > 40) {
            return false;
        }
        String normalised = Normalizer.normalize(content, Normalizer.Form.NFC)
                .toLowerCase(Locale.ROOT)
                .replaceAll("[\\p{Punct}\\s]+", " ")
                .strip();
        return PHRASES.contains(normalised);
    }
}
