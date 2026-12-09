package com.conduit.backendgateway.storage;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import org.junit.jupiter.api.Test;

/** K4: xoa file chi theo dia chi thuoc DUNG bucket cua Conduit. Khong can kho S3 that. */
class S3ObjectStorageTest {

    @Test
    void keyIsTheRestOfTheUrlAfterTheBucket() {
        assertThat(S3ObjectStorage.keyOf("s3://conduit-kb/agents/a/b/x.pdf", "conduit-kb"))
                .isEqualTo("agents/a/b/x.pdf");
    }

    @Test
    void urlOfAnotherBucketOrMalformedIsRejected() {
        for (String bad : new String[] {
                "s3://other-bucket/agents/x.pdf", "s3://conduit-kb-2/x.pdf", "s3://conduit-kb/", "conduit-kb/x.pdf",
                "https://host/conduit-kb/x.pdf", null}) {
            assertThatThrownBy(() -> S3ObjectStorage.keyOf(bad, "conduit-kb"))
                    .as(String.valueOf(bad))
                    .isInstanceOf(IllegalArgumentException.class);
        }
    }
}
