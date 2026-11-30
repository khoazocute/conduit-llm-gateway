package com.conduit.backendgateway.rag;

import java.time.Duration;
import lombok.Getter;
import lombok.Setter;
import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties(prefix = "app.ai-service")
@Getter
@Setter
public class AiServiceProperties {
    private String baseUrl = "http://localhost:8000";
    // Token noi bo: chi backend duoc goi ai-service (moi lan goi embedding la mot lan ton phi).
    private String token = "";
    private Duration connectTimeout = Duration.ofSeconds(5);
    private Duration readTimeout = Duration.ofSeconds(120);
    // TASK-78: trich quan he goi LLM tung doan (toi da 100 doan) nen lau hon nhieu so voi embedding.
    private Duration graphIngestReadTimeout = Duration.ofMinutes(10);

    public Duration getGraphIngestReadTimeout() {
        return graphIngestReadTimeout;
    }

    public void setGraphIngestReadTimeout(Duration graphIngestReadTimeout) {
        this.graphIngestReadTimeout = graphIngestReadTimeout;
    }
}
