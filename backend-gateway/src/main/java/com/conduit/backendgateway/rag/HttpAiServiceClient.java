package com.conduit.backendgateway.rag;

import java.util.Map;
import org.springframework.core.io.ByteArrayResource;
import org.springframework.http.MediaType;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.util.LinkedMultiValueMap;
import org.springframework.util.MultiValueMap;
import org.springframework.web.client.RestClient;

@Component
public class HttpAiServiceClient implements AiServiceClient {

    private final RestClient restClient;
    private final RestClient graphIngestClient;
    private final String token;

    public HttpAiServiceClient(AiServiceProperties properties) {
        SimpleClientHttpRequestFactory requestFactory = new SimpleClientHttpRequestFactory();
        requestFactory.setConnectTimeout(properties.getConnectTimeout());
        requestFactory.setReadTimeout(properties.getReadTimeout());
        this.restClient = RestClient.builder()
                .baseUrl(properties.getBaseUrl())
                .requestFactory(requestFactory)
                .build();
        SimpleClientHttpRequestFactory graphFactory = new SimpleClientHttpRequestFactory();
        graphFactory.setConnectTimeout(properties.getConnectTimeout());
        graphFactory.setReadTimeout(properties.getGraphIngestReadTimeout());
        this.graphIngestClient = RestClient.builder()
                .baseUrl(properties.getBaseUrl())
                .requestFactory(graphFactory)
                .build();
        this.token = properties.getToken();
    }

    @Override
    public ChunkEmbeddingResult chunkAndEmbed(String fileName, byte[] data) {
        return chunkAndEmbed(fileName, data, null, null);
    }

    @Override
    public ChunkEmbeddingResult chunkAndEmbed(
            String fileName, byte[] data, String method, Map<String, Object> params) {
        MultiValueMap<String, Object> form = new LinkedMultiValueMap<>();
        if (method != null) {
            form.add("method", method);
            form.add("params", toJson(params == null ? Map.of() : params));
        }
        form.add("file", new ByteArrayResource(data) {
            @Override
            public String getFilename() {
                return fileName;
            }
        });
        return restClient.post()
                .uri("/chunk-embed")
                .header("X-Internal-Token", token)
                .contentType(MediaType.MULTIPART_FORM_DATA)
                .body(form)
                .retrieve()
                .body(ChunkEmbeddingResult.class);
    }

    @Override
    public GraphIngestResult graphIngest(
            String fileName, byte[] data, java.util.UUID agentId, java.util.UUID knowledgeBaseId,
            String method, Map<String, Object> params) {
        MultiValueMap<String, Object> form = new LinkedMultiValueMap<>();
        form.add("file", new ByteArrayResource(data) {
            @Override
            public String getFilename() {
                return fileName;
            }
        });
        form.add("agent_id", agentId.toString());
        form.add("knowledge_base_id", knowledgeBaseId.toString());
        if (method != null) {
            form.add("method", method);
            form.add("params", toJson(params == null ? Map.of() : params));
        }
        return graphIngestClient.post()
                .uri("/graph/ingest")
                .header("X-Internal-Token", token)
                .contentType(MediaType.MULTIPART_FORM_DATA)
                .body(form)
                .retrieve()
                .body(GraphIngestResult.class);
    }

    @Override
    public void graphDelete(java.util.UUID agentId, java.util.UUID knowledgeBaseId) {
        restClient.post()
                .uri("/graph/delete")
                .header("X-Internal-Token", token)
                .contentType(MediaType.APPLICATION_JSON)
                .body(Map.of("agent_id", agentId.toString(), "knowledge_base_id", knowledgeBaseId.toString()))
                .retrieve()
                .toBodilessEntity();
    }

    @Override
    public GraphQueryResult graphQuery(java.util.UUID agentId, String question, int topK) {
        return restClient.post()
                .uri("/graph/query")
                .header("X-Internal-Token", token)
                .contentType(MediaType.APPLICATION_JSON)
                .body(Map.of("agent_id", agentId.toString(), "question", question, "top_k", topK))
                .retrieve()
                .body(GraphQueryResult.class);
    }

    private static String toJson(Map<String, Object> params) {
        try {
            return new com.fasterxml.jackson.databind.ObjectMapper().writeValueAsString(params);
        } catch (com.fasterxml.jackson.core.JsonProcessingException e) {
            throw new IllegalArgumentException("chunking params are not serialisable", e);
        }
    }

    @Override
    public QueryRewrite analyzeQuery(String text) {
        return restClient.post()
                .uri("/analyze-query")
                .header("X-Internal-Token", token)
                .contentType(MediaType.APPLICATION_JSON)
                .body(Map.of("text", text))
                .retrieve()
                .body(QueryRewrite.class);
    }

    @Override
    public QueryEmbedding embedQuery(String text) {
        return restClient.post()
                .uri("/embed")
                .header("X-Internal-Token", token)
                .contentType(MediaType.APPLICATION_JSON)
                .body(Map.of("text", text))
                .retrieve()
                .body(QueryEmbedding.class);
    }
}
