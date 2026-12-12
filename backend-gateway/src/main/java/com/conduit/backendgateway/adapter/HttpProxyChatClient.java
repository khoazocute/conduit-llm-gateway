package com.conduit.backendgateway.adapter;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.io.File;
import java.io.IOException;
import java.time.Duration;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.stereotype.Component;
import org.springframework.web.reactive.function.client.WebClient;
import org.springframework.web.reactive.function.client.WebClientResponseException;

@Component
public class HttpProxyChatClient implements ProxyChatClient {

    // Proxy/upstream provider can hang far longer than a user will wait (seen
    // with Gemini 503 "high demand" retries) - without an explicit timeout,
    // WebClient.block() waits indefinitely and the SSE response never
    // resolves client-side ("Assistant is typing..." forever, no error).
    private static final Duration REQUEST_TIMEOUT = Duration.ofSeconds(45);

    // LiteLLM's grouped model_name (e.g. "conduit-pool", H1 - proxy-configs/litellm/config.yaml)
    // echoes the GROUP name back in the JSON body's "model" field, not the deployment actually
    // chosen by routing_strategy - the real one is only in this response header, and it already
    // matches our alias (model_info.id in config.yaml was set to equal it), no aliasOf() needed.
    private static final String LITELLM_MODEL_ID_HEADER = "x-litellm-model-id";
    // TASK-51: after a `fallbacks` hop (conduit-pool -> claude-haiku) the answer comes from a
    // standalone model group whose name IS our alias, while its deployment id may be an
    // auto-generated hash (no model_info.id) that matches nothing in model_pricing -> cost 0
    // silently. So: outside the pool, the group name is the reliable alias.
    private static final String LITELLM_MODEL_GROUP_HEADER = "x-litellm-model-group";
    static final String LITELLM_POOL_GROUP = "conduit-pool";

    // Portkey OSS reads its Config object from THIS request header, not from an Authorization
    // bearer token (H2, docs/portkey-routing-notes.md) - and, unlike LiteLLM's os.environ/VAR, it
    // does NOT interpolate "$VAR" placeholders itself, so the caller must substitute real key
    // values before sending it (also found in H2).
    private static final String PORTKEY_CONFIG_HEADER = "x-portkey-config";

    // Design Y (K2/K3): Portkey routes on metadata.prompt_len, but cannot measure the prompt
    // itself, so the app computes it and sends it here. Only Portkey gets it - LiteLLM and Bifrost
    // don't need it, and putting a "metadata" field in the body risks it being forwarded to the
    // upstream provider.
    private static final String PORTKEY_METADATA_HEADER = "x-portkey-metadata";

    // Portkey reports which config target answered as "config.targets[N]" (checked live 16/10).
    private static final String PORTKEY_TARGET_INDEX_HEADER = "x-portkey-last-used-option-index";
    private static final Pattern PORTKEY_TARGET_INDEX = Pattern.compile("targets\\[(\\d+)]");

    private final WebClient webClient;
    private final ChatProxyProperties properties;
    // Target names in proxy-configs/portkey/config.json, in order; each name equals the
    // model_pricing alias. Empty unless activeProxy=portkey.
    private final List<String> portkeyTargetNames;

    public HttpProxyChatClient(ChatProxyProperties properties) {
        this.properties = properties;
        WebClient.Builder builder = WebClient.builder()
                .baseUrl(properties.activeBaseUrl())
                .defaultHeader(HttpHeaders.AUTHORIZATION, "Bearer " + properties.activeApiKey());
        if ("portkey".equals(properties.getActiveProxy())) {
            JsonNode portkeyConfig = readPortkeyConfig(properties.getPortkeyConfigPath());
            this.portkeyTargetNames = targetNames(portkeyConfig);
            builder.defaultHeader(PORTKEY_CONFIG_HEADER, toPortkeyConfigHeader(portkeyConfig));
        } else {
            this.portkeyTargetNames = List.of();
        }
        this.webClient = builder.build();
    }

    private static List<String> targetNames(JsonNode portkeyConfig) {
        List<String> names = new ArrayList<>();
        portkeyConfig.path("targets").forEach(t -> names.add(t.path("name").asText()));
        return List.copyOf(names);
    }

    private static JsonNode readPortkeyConfig(String configPath) {
        ObjectMapper mapper = new ObjectMapper();
        JsonNode root;
        try {
            root = mapper.readTree(new File(configPath));
        } catch (IOException e) {
            throw new IllegalStateException(
                    "Cannot read Portkey config at " + configPath + " (app.chat.portkey-config-path)", e);
        }
        substituteEnvVars(root);
        return root;
    }

    private static String toPortkeyConfigHeader(JsonNode portkeyConfig) {
        try {
            return new ObjectMapper().writeValueAsString(portkeyConfig);
        } catch (IOException e) {
            throw new IllegalStateException("Cannot serialize Portkey config", e);
        }
    }

    // Walks the whole config tree replacing any string value like "$OPENAI_API_KEY" with the
    // real environment variable's value - generic (not hardcoded to "targets"/"api_key") so it
    // still works if proxy-configs/portkey/config.json's shape changes later.
    private static void substituteEnvVars(JsonNode node) {
        if (node.isObject()) {
            ObjectNode obj = (ObjectNode) node;
            obj.fieldNames().forEachRemaining(field -> {
                JsonNode child = obj.get(field);
                if (child.isTextual() && child.asText().startsWith("$")) {
                    obj.put(field, System.getenv().getOrDefault(child.asText().substring(1), ""));
                } else {
                    substituteEnvVars(child);
                }
            });
        } else if (node.isArray()) {
            node.forEach(HttpProxyChatClient::substituteEnvVars);
        }
    }

    @Override
    public ChatCompletionResult complete(String model, List<ChatTurn> messages) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("model", properties.upstreamModel(model));
        body.put("messages", messages.stream()
                .map(t -> Map.of("role", t.role(), "content", t.content()))
                .toList());
        if (properties.getMaxTokens() > 0) {
            body.put("max_tokens", properties.getMaxTokens());
        }
        if (properties.getTemperature() >= 0) {
            body.put("temperature", properties.getTemperature());
        }
        List<String> fallbacks = properties.fallbacksFor(model);
        if (!fallbacks.isEmpty()) {
            body.put("fallbacks", fallbacks);
        }

        long start = System.currentTimeMillis();
        ResponseEntity<JsonNode> entity = send(body, messages);
        int latencyMs = (int) (System.currentTimeMillis() - start);

        JsonNode response = requireBody(entity);
        String content = content(response);
        String returnedModel = resolveReturnedModel(response, entity.getHeaders(), model);
        JsonNode usage = response.path("usage");
        return new ChatCompletionResult(content, returnedModel, intOrNull(usage, "prompt_tokens"),
                intOrNull(usage, "completion_tokens"), latencyMs);
    }

    // H5: cung endpoint, model co san web search; khong gui fallbacks (chua co model search du phong).
    @Override
    public ChatCompletionResult completeWithWebSearch(List<ChatTurn> messages) {
        if (!"litellm".equals(properties.getActiveProxy())) {
            throw new ProxyChatException("Web search is only available through LiteLLM", null);
        }
        ChatProxyProperties.WebSearch web = properties.getWebSearch();
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("model", web.getModel());
        body.put("messages", messages.stream()
                .map(t -> Map.of("role", t.role(), "content", t.content()))
                .toList());
        body.put("web_search_options", Map.of("search_context_size", web.getContextSize()));
        if (properties.getMaxTokens() > 0) {
            body.put("max_tokens", properties.getMaxTokens());
        }
        if (properties.getTemperature() >= 0) {
            body.put("temperature", properties.getTemperature());
        }

        long start = System.currentTimeMillis();
        ResponseEntity<JsonNode> entity = send(body, messages);
        int latencyMs = (int) (System.currentTimeMillis() - start);

        JsonNode response = requireBody(entity);
        JsonNode usage = response.path("usage");
        return new ChatCompletionResult(content(response), web.getPricingModel(), intOrNull(usage, "prompt_tokens"),
                intOrNull(usage, "completion_tokens"), latencyMs,
                citations(response.path("choices").path(0).path("message")),
                usage.path("server_tool_use").path("web_search_requests").asInt(0));
    }

    /** Toi da bao nhieu trang web duoc ghi lam nguon. */
    static final int MAX_CITATIONS = 5;

    // LiteLLM tra trich dan cua Anthropic o provider_specific_fields.citations (mang cac mang), cua OpenAI o
    // annotations[].url_citation. Gop theo URL, giu thu tu xuat hien.
    static List<WebCitation> citations(JsonNode message) {
        Map<String, WebCitation> byUrl = new LinkedHashMap<>();
        for (JsonNode group : message.path("provider_specific_fields").path("citations")) {
            for (JsonNode c : group.isArray() ? group : List.of(group)) {
                addCitation(byUrl, c);
            }
        }
        for (JsonNode a : message.path("annotations")) {
            addCitation(byUrl, a.path("url_citation"));
        }
        return byUrl.values().stream().limit(MAX_CITATIONS).toList();
    }

    private static void addCitation(Map<String, WebCitation> byUrl, JsonNode c) {
        String url = c.path("url").asText("");
        // Chi nhan link http(s): URL hien thanh the <a> tren giao dien.
        if (url.startsWith("https://") || url.startsWith("http://")) {
            byUrl.putIfAbsent(url, new WebCitation(c.path("title").asText(null), url));
        }
    }

    private static JsonNode requireBody(ResponseEntity<JsonNode> entity) {
        JsonNode response = entity == null ? null : entity.getBody();
        if (response == null) {
            throw new ProxyChatException("Empty response from proxy", null);
        }
        return response;
    }

    private static String content(JsonNode response) {
        JsonNode content = response.path("choices").path(0).path("message").path("content");
        return content.isMissingNode() ? null : content.asText();
    }

    private static Integer intOrNull(JsonNode node, String field) {
        return node.has(field) ? node.get(field).asInt() : null;
    }

    private ResponseEntity<JsonNode> send(Map<String, Object> body, List<ChatTurn> messages) {
        try {
            WebClient.RequestBodySpec request = webClient.post()
                    .uri("/chat/completions")
                    .contentType(MediaType.APPLICATION_JSON);
            if ("portkey".equals(properties.getActiveProxy())) {
                request = request.header(PORTKEY_METADATA_HEADER,
                        "{\"prompt_len\":" + promptLength(messages) + "}");
            }
            return request
                    .bodyValue(body)
                    .retrieve()
                    .toEntity(JsonNode.class)
                    .block(REQUEST_TIMEOUT);
        } catch (WebClientResponseException e) {
            throw new ProxyChatException(
                    "Proxy returned " + e.getStatusCode() + ": " + e.getResponseBodyAsString(), e);
        } catch (Exception e) {
            throw new ProxyChatException(
                    "Failed to call proxy (timed out after " + REQUEST_TIMEOUT.getSeconds() + "s or network error): "
                            + e.getMessage(),
                    e);
        }
    }

    // Bifrost's top-level "model" is the provider's resolved id (e.g. gemini-3.8-flash), which
    // matches nothing in model_pricing; routing_info names the deployment that actually answered,
    // including after a fallback. LiteLLM's grouped alias (H1) needs the header instead - see
    // LITELLM_MODEL_ID_HEADER above.
    private String resolveReturnedModel(JsonNode response, HttpHeaders headers, String requestedAlias) {
        String litellmAlias = litellmAlias(
                headers.getFirst(LITELLM_MODEL_GROUP_HEADER), headers.getFirst(LITELLM_MODEL_ID_HEADER));
        if (litellmAlias != null) {
            return litellmAlias;
        }
        JsonNode routing = response.path("extra_fields").path("routing_info");
        if (routing.hasNonNull("provider") && routing.hasNonNull("model")) {
            return properties.aliasOf(routing.get("provider").asText() + "/" + routing.get("model").asText());
        }
        if ("portkey".equals(properties.getActiveProxy())) {
            // Design Y: Portkey picks the model from metadata.prompt_len, so the requested alias
            // is NOT the model used (the old H2 assumption of a static 1:1 mapping no longer
            // holds). Its top-level "model" is the provider's dated id (e.g.
            // "gpt-4o-mini-2024-07-18"), which matches nothing in model_pricing - the target
            // index header is the reliable source. If it is missing, return that raw id rather
            // than guess: it shows up as an unknown model when routing_decisions is checked,
            // instead of being silently recorded as the requested alias.
            String alias = portkeyTargetAlias(headers.getFirst(PORTKEY_TARGET_INDEX_HEADER), portkeyTargetNames);
            if (alias != null) {
                return alias;
            }
            return response.hasNonNull("model") ? response.get("model").asText() : requestedAlias;
        }
        return response.hasNonNull("model") ? properties.aliasOf(response.get("model").asText()) : requestedAlias;
    }

    // Inside the cost-routed pool the group is "conduit-pool" and the deployment id (model_info.id
    // in config.yaml) is the alias; after a fallback hop the group itself is the alias.
    static String litellmAlias(String modelGroup, String modelId) {
        boolean hasGroup = modelGroup != null && !modelGroup.isBlank();
        boolean hasId = modelId != null && !modelId.isBlank();
        if (hasGroup && !LITELLM_POOL_GROUP.equals(modelGroup)) {
            return modelGroup;
        }
        return hasId ? modelId : null;
    }

    // Length of the latest user message in characters (code points, same as Python len() used
    // to set the thresholds in docs/routing-policy.md section 7). Only the latest message counts,
    // matching Bifrost's message_history_count=1.
    static int promptLength(List<ChatTurn> messages) {
        for (int i = messages.size() - 1; i >= 0; i--) {
            ChatTurn turn = messages.get(i);
            if ("user".equals(turn.role())) {
                String content = turn.content() == null ? "" : turn.content();
                return content.codePointCount(0, content.length());
            }
        }
        return 0;
    }

    // "config.targets[2]" -> name of target 2, which equals its model_pricing alias. Null when the
    // header is missing, malformed or points past the configured targets.
    static String portkeyTargetAlias(String headerValue, List<String> targetNames) {
        if (headerValue == null) {
            return null;
        }
        Matcher m = PORTKEY_TARGET_INDEX.matcher(headerValue);
        if (!m.find()) {
            return null;
        }
        int index = Integer.parseInt(m.group(1));
        return index < targetNames.size() ? targetNames.get(index) : null;
    }
}
