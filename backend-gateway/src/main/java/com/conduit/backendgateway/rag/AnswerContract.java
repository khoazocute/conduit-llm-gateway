package com.conduit.backendgateway.rag;

import com.conduit.backendgateway.domain.enums.AnswerStatus;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Doc va kiem tra dong trang thai cuoi cau tra loi ({@code ReferenceContext.ANSWER_CONTRACT}). Trang thai do model tu
 * bao nen chi la tin hieu: no duoc doi chieu voi viec co doan lien quan hay khong, va khong bao gio mac dinh thanh
 * ANSWERED. Khong co buoc nao kiem tung khang dinh voi doan trich: ANSWERED va grounded=true la loi model tu bao,
 * khong duoc trinh bay nhu "da xac minh". {@code experiments/rag/eval_rag_e2e.py} co ban Python cua cung luat; ca test dung chung o
 * {@code src/test/resources/answer-contract-cases.json}.
 */
public final class AnswerContract {

    /** Dung dinh dang: ca dong la "STATUS: <gia tri>". */
    private static final Pattern EXACT =
            Pattern.compile("STATUS: (ANSWERED|PARTIAL|INSUFFICIENT_EVIDENCE)");
    /** Dong trang thai viet sai (in dam, them dau cham, sai hoa thuong gia tri): go di nhung khong tin. */
    private static final Pattern MALFORMED =
            Pattern.compile("[*_`> \\t]*STATUS[*_` \\t]*:.*(?i:ANSWERED|PARTIAL|INSUFFICIENT).*");

    /** Model viet trang thai ngay sau cau cuoi, cung dong (gap that voi cau tu choi): van tach ra. */
    private static final Pattern INLINE =
            Pattern.compile("(.*[.!?\u2026])[ \\t]+STATUS: (ANSWERED|PARTIAL|INSUFFICIENT_EVIDENCE)");

    /**
     * @param content cau tra loi da bo dong trang thai
     * @param status null = luot nay khong phai cau tra loi tu tai lieu (chao hoi / bo nho khi khong co doan nao)
     * @param grounded gia tri cho messages.grounded
     */
    public record Resolution(String content, AnswerStatus status, Boolean grounded) {
    }

    private AnswerContract() {
    }

    /** Cau tra loi bi cat giua dong trang thai ("STATUS", "STATUS: ANSW"): go mau thua, khong tin. */
    private static boolean truncatedStatus(String line) {
        if (!line.startsWith("STATUS")) {
            return false;
        }
        for (AnswerStatus s : new AnswerStatus[] {
                AnswerStatus.ANSWERED, AnswerStatus.PARTIAL, AnswerStatus.INSUFFICIENT_EVIDENCE}) {
            if (("STATUS: " + s.name()).startsWith(line)) {
                return true;
            }
        }
        return false;
    }

    /**
     * {@code pipelineGrounded}: false = khong doan nao lien quan; true = co doan; null = co doan nhung duong cu
     * (agent chua co rag_config) khong ghi grounded.
     */
    public static Resolution resolve(String raw, Boolean pipelineGrounded) {
        String content = raw == null ? "" : raw.strip();
        AnswerStatus declared = null;
        int lastBreak = content.lastIndexOf('\n');
        String lastLine = content.substring(lastBreak + 1).strip();
        Matcher exact = EXACT.matcher(lastLine);
        if (exact.matches()) {
            declared = AnswerStatus.valueOf(exact.group(1));
        }
        Matcher inline = INLINE.matcher(lastLine);
        if (declared != null || MALFORMED.matcher(lastLine).matches() || truncatedStatus(lastLine)) {
            content = content.substring(0, lastBreak + 1).strip();
        } else if (inline.matches()) {
            declared = AnswerStatus.valueOf(inline.group(2));
            content = (content.substring(0, lastBreak + 1) + inline.group(1)).strip();
        }
        if (content.isEmpty()) {
            return new Resolution(ReferenceContext.NO_DOC_PHRASE, AnswerStatus.INSUFFICIENT_EVIDENCE, false);
        }
        // Cau tu choi chuan thang dong trang thai mau thuan voi no.
        if (declared == AnswerStatus.INSUFFICIENT_EVIDENCE || ReferenceContext.isRefusal(content)) {
            return new Resolution(content, AnswerStatus.INSUFFICIENT_EVIDENCE, false);
        }
        if (Boolean.FALSE.equals(pipelineGrounded)) {
            // Khong co bang chung tai lieu: ANSWERED chi co the la chao hoi / bo nho; PARTIAL la vo ly.
            return new Resolution(content, declared == AnswerStatus.ANSWERED ? null : AnswerStatus.UNKNOWN, null);
        }
        if (declared == null) {
            return new Resolution(content, AnswerStatus.UNKNOWN, null);
        }
        return new Resolution(content, declared, pipelineGrounded);
    }
}
