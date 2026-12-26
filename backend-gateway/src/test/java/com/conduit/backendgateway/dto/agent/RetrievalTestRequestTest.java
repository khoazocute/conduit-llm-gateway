package com.conduit.backendgateway.dto.agent;

import static org.assertj.core.api.Assertions.assertThat;

import jakarta.validation.Validation;
import jakarta.validation.Validator;
import jakarta.validation.ValidatorFactory;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;

/** K1 (tuần 21/12): câu ConditionalQA (tình huống + câu hỏi) dài tới 697 ký tự phải thử truy hồi được. */
class RetrievalTestRequestTest {

    private static ValidatorFactory factory;
    private static Validator validator;

    @BeforeAll
    static void setUp() {
        factory = Validation.buildDefaultValidatorFactory();
        validator = factory.getValidator();
    }

    @AfterAll
    static void tearDown() {
        factory.close();
    }

    @Test
    void acceptsLongScenarioQuestion() {
        assertThat(validator.validate(new RetrievalTestRequest("a".repeat(697), null))).isEmpty();
        assertThat(validator.validate(new RetrievalTestRequest("a".repeat(RetrievalTestRequest.MAX_QUESTION_CHARS),
                null))).isEmpty();
    }

    @Test
    void rejectsQuestionOverLimit() {
        assertThat(validator.validate(new RetrievalTestRequest(
                "a".repeat(RetrievalTestRequest.MAX_QUESTION_CHARS + 1), null)))
                .extracting(v -> v.getPropertyPath().toString()).containsExactly("question");
    }

    @Test
    void stillRejectsBlankQuestion() {
        assertThat(validator.validate(new RetrievalTestRequest("  ", null))).isNotEmpty();
    }
}
