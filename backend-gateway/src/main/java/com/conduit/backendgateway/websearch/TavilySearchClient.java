package com.conduit.backendgateway.websearch;

import com.fasterxml.jackson.databind.JsonNode;
import java.time.Duration;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.springframework.http.MediaType;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

@Component
public class TavilySearchClient implements WebSearchClient {

    // Tavily nhan cau hoi ngan; cat de tin nhan dai khong bi tu choi.
    private static final int MAX_QUERY_CHARS = 400;

    private final WebSearchProperties properties;
    private final RestClient restClient;

    public TavilySearchClient(WebSearchProperties properties) {
        this.properties = properties;
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(Duration.ofSeconds(5));
        factory.setReadTimeout(Duration.ofSeconds(20));
        this.restClient = RestClient.builder().requestFactory(factory).build();
    }

    @Override
    public List<WebResult> search(String query) {
        if (properties.getApiKey() == null || properties.getApiKey().isBlank()) {
            throw new WebSearchException("Web search is not configured (TAVILY_API_KEY is empty)", null);
        }
        JsonNode body;
        try {
            body = restClient.post()
                    .uri(properties.getApiUrl())
                    .header("Authorization", "Bearer " + properties.getApiKey())
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(Map.of(
                            "query", query.length() <= MAX_QUERY_CHARS ? query : query.substring(0, MAX_QUERY_CHARS),
                            "max_results", properties.getMaxResults(),
                            "search_depth", "basic"))
                    .retrieve()
                    .body(JsonNode.class);
        } catch (RestClientException e) {
            throw new WebSearchException("Web search failed: " + e.getMessage(), e);
        }
        return parse(body, properties.getMaxResults(), properties.getMaxCharsPerResult());
    }

    static List<WebResult> parse(JsonNode body, int maxResults, int maxChars) {
        Map<String, WebResult> byUrl = new LinkedHashMap<>();
        if (body != null) {
            for (JsonNode r : body.path("results")) {
                String url = r.path("url").asText("");
                // Chi nhan link http(s): URL hien thanh the <a> tren giao dien.
                if (!url.startsWith("https://") && !url.startsWith("http://")) {
                    continue;
                }
                String content = r.path("content").asText("");
                byUrl.putIfAbsent(url, new WebResult(
                        r.path("title").asText(""), url,
                        content.length() <= maxChars ? content : content.substring(0, maxChars)));
            }
        }
        return byUrl.values().stream().limit(maxResults).toList();
    }
}
