package com.conduit.backendgateway.service;

import com.conduit.backendgateway.adapter.ChatCompletionResult;
import com.conduit.backendgateway.adapter.ChatProxyProperties;
import com.conduit.backendgateway.adapter.ChatTurn;
import com.conduit.backendgateway.adapter.ProxyChatClient;
import com.conduit.backendgateway.adapter.ProxyChatException;
import com.conduit.backendgateway.domain.Agent;
import com.conduit.backendgateway.domain.rag.RagSource;
import com.conduit.backendgateway.rag.AiServiceClient;
import com.conduit.backendgateway.rag.AnswerContract;
import com.conduit.backendgateway.rag.AttachmentChunk;
import com.conduit.backendgateway.rag.SuggestedQuestions;
import com.conduit.backendgateway.domain.rag.MessageSuggestions;
import com.conduit.backendgateway.domain.rag.RagConfig;
import com.conduit.backendgateway.exception.WebSearchNotAvailableException;
import com.conduit.backendgateway.rag.ReferenceContext;
import com.conduit.backendgateway.websearch.WebResult;
import com.conduit.backendgateway.websearch.WebSearchClient;
import com.conduit.backendgateway.websearch.WebSearchException;
import com.conduit.backendgateway.websearch.WebSearchProperties;
import com.conduit.backendgateway.repository.KnowledgeBaseRepository.RetrievedChunk;
import com.conduit.backendgateway.domain.Conversation;
import com.conduit.backendgateway.domain.Message;
import com.conduit.backendgateway.domain.ModelPricing;
import com.conduit.backendgateway.domain.RoutingDecision;
import com.conduit.backendgateway.domain.enums.AnswerStatus;
import com.conduit.backendgateway.domain.UsageLog;
import com.conduit.backendgateway.domain.enums.CreditTxType;
import com.conduit.backendgateway.domain.enums.LlmProvider;
import com.conduit.backendgateway.domain.enums.MessageRole;
import com.conduit.backendgateway.domain.enums.RoutingProxy;
import com.conduit.backendgateway.domain.enums.UnitType;
import com.conduit.backendgateway.domain.enums.UsageStatus;
import com.conduit.backendgateway.dto.conversation.MessageResponse;
import com.conduit.backendgateway.exception.InsufficientCreditException;
import com.conduit.backendgateway.repository.AgentRepository;
import com.conduit.backendgateway.repository.MessageRepository;
import com.conduit.backendgateway.repository.ModelPricingRepository;
import com.conduit.backendgateway.repository.RoutingDecisionRepository;
import com.conduit.backendgateway.repository.UsageLogRepository;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.context.annotation.Lazy;
import org.springframework.orm.ObjectOptimisticLockingFailureException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

@Service
public class ChatService {

    private static final Logger log = LoggerFactory.getLogger(ChatService.class);
    static final int BILLING_MAX_ATTEMPTS = 8;
    private static final long BILLING_BACKOFF_BASE_MS = 10;
    private static final long BILLING_BACKOFF_CAP_MS = 400;

    private final ConversationService conversationService;
    private final MessageRepository messageRepository;
    private final ProxyChatClient proxyChatClient;
    private final CreditService creditService;
    private final ModelPricingRepository modelPricingRepository;
    private final UsageLogRepository usageLogRepository;
    private final RoutingDecisionRepository routingDecisionRepository;
    private final ChatProxyProperties chatProxyProperties;
    private final AgentRepository agentRepository;
    private final RagPipeline ragPipeline;
    private final ConversationMemoryService memoryService;
    // K2: rut bo nho dai han sau luot thanh cong (null o constructor cho test cu = tat).
    private final UserMemoryService userMemoryService;
    /** Toi da so luot truoc cau hoi dua cho pipeline (history_turns cua rewrite_query: 1-10). */
    static final int PIPELINE_HISTORY_TURNS = 10;
    // H5: sinh cau hoi goi y sau cau tu choi (null o constructor cho test cu = khong goi y cau hoi).
    private final AiServiceClient aiServiceClient;
    private final WebSearchClient webSearchClient;
    private final WebSearchProperties webSearchProperties;
    private static final java.util.regex.Pattern WEB_PREFIX =
            java.util.regex.Pattern.compile("(?iu)^\\s*Tìm trên web\\s*:\\s*");
    /** Toi da doan gui cho /suggest-questions va do dai moi doan / moi cau goi y. */
    static final int SUGGEST_EXCERPTS = 2;
    static final int SUGGEST_EXCERPT_CHARS = 600;
    static final int SUGGESTION_MAX_CHARS = 200;
    // Self-injection so @Transactional billing below goes through the Spring
    // AOP proxy (see CreditService for the same pattern/reasoning).
    private final ChatService self;

    /** Cho test cu: bo nho "gui toan bo lich su" (cua so vo han), hanh vi y het truoc K1. */
    public ChatService(
            ConversationService conversationService,
            MessageRepository messageRepository,
            ProxyChatClient proxyChatClient,
            CreditService creditService,
            ModelPricingRepository modelPricingRepository,
            UsageLogRepository usageLogRepository,
            RoutingDecisionRepository routingDecisionRepository,
            ChatProxyProperties chatProxyProperties,
            AgentRepository agentRepository,
            RagPipeline ragPipeline,
            ChatService self) {
        this(conversationService, messageRepository, proxyChatClient, creditService, modelPricingRepository,
                usageLogRepository, routingDecisionRepository, chatProxyProperties, agentRepository, ragPipeline,
                ConversationMemoryService.fullHistory(messageRepository), null, null, null, new WebSearchProperties(), self);
    }

    @Autowired
    public ChatService(
            ConversationService conversationService,
            MessageRepository messageRepository,
            ProxyChatClient proxyChatClient,
            CreditService creditService,
            ModelPricingRepository modelPricingRepository,
            UsageLogRepository usageLogRepository,
            RoutingDecisionRepository routingDecisionRepository,
            ChatProxyProperties chatProxyProperties,
            AgentRepository agentRepository,
            RagPipeline ragPipeline,
            ConversationMemoryService memoryService,
            UserMemoryService userMemoryService,
            AiServiceClient aiServiceClient,
            WebSearchClient webSearchClient,
            WebSearchProperties webSearchProperties,
            @Lazy ChatService self) {
        this.conversationService = conversationService;
        this.messageRepository = messageRepository;
        this.proxyChatClient = proxyChatClient;
        this.creditService = creditService;
        this.modelPricingRepository = modelPricingRepository;
        this.usageLogRepository = usageLogRepository;
        this.routingDecisionRepository = routingDecisionRepository;
        this.chatProxyProperties = chatProxyProperties;
        this.agentRepository = agentRepository;
        this.ragPipeline = ragPipeline;
        this.memoryService = memoryService;
        this.userMemoryService = userMemoryService;
        this.aiServiceClient = aiServiceClient;
        this.webSearchClient = webSearchClient;
        this.webSearchProperties = webSearchProperties;
        this.self = self;
    }

    public void sendMessage(UUID conversationId, UUID userId, String content, SseEmitter emitter) {
        sendMessage(conversationId, userId, content, false, emitter);
    }

    /** H5: web_search=true chi nhan khi agent cua hoi thoai bat module web_search (ABAC qua getOwned). */
    public void checkWebSearchAllowed(UUID conversationId, UUID userId) {
        Conversation conversation = conversationService.getOwned(conversationId, userId);
        RagConfig config = agentRepository.findById(conversation.getAgentId()).map(Agent::getRagConfig).orElse(null);
        if (!RagPipeline.webSearchEnabled(config)) {
            throw new WebSearchNotAvailableException("This agent does not offer web search");
        }
    }

    public void sendMessage(
            UUID conversationId, UUID userId, String content, boolean webSearch, SseEmitter emitter) {
        // Defense in depth: this runs on its own virtual thread (see
        // ConversationController), completely detached from the request
        // thread - NOTHING may escape uncaught here, or the SseEmitter is
        // left in limbo and the connection hangs/breaks with no clean error.
        try {
            if (webSearch) {
                doWebSearch(conversationId, userId, content, null, emitter);
            } else {
                doSendMessage(conversationId, userId, content, emitter);
            }
        } catch (Exception e) {
            emitError(emitter, "Unexpected error: " + e.getMessage());
        }
    }

    private void doSendMessage(UUID conversationId, UUID userId, String content, SseEmitter emitter) {
        Conversation conversation = conversationService.getOwned(conversationId, userId); // ABAC check

        // H5: "ok" / "tim di" ngay sau cau tu choi co de nghi tim web = bam nut tim web.
        String offered = offeredWebSearch(conversation, content);
        if (offered != null) {
            doWebSearch(conversationId, userId, content, offered, emitter);
            return;
        }

        Message userMessage = new Message();
        userMessage.setConversationId(conversationId);
        userMessage.setRole(MessageRole.user);
        userMessage.setContent(content);
        messageRepository.saveAndFlush(userMessage);

        // K1: [tom tat phan cu] + N tin nhan gan nhat (gom tin nhan vua luu) thay cho TOAN BO lich su.
        List<ChatTurn> history = memoryService.promptHistory(conversationId);
        // TASK-66 (D8): instructions cua agent thanh luot "system" o DAU danh sach. Rong/NULL thi
        // request y het luc do thuc nghiem. Khong lam lech dinh tuyen Portkey: promptLength() chi
        // dem tin nhan user cuoi. instructions ton token moi luot va tinh vao credit nguoi dung.
        Agent agent = agentRepository.findById(conversation.getAgentId()).orElse(null);
        String instructions = agent == null ? null : agent.getInstructions();
        // TASK-57b/80 (RAG): doan tai lieu cua DUNG agent cua hoi thoai, thanh luot "ngu canh tham khao"
        // ngay truoc cau hoi, theo pipeline cau hinh cua agent (RagPipeline). Agent khong co tai lieu
        // hoac khong co rag_config -> khong them gi, request y het truoc day.
        // Pipeline (rewrite_query use_history) chi can cac luot TRUOC cau hoi nay, khong co luot tom tat.
        List<ChatTurn> recent = memoryService.recentTurns(conversationId, PIPELINE_HISTORY_TURNS + 1);
        RagPipeline.Result rag = ragPipeline.run(
                conversation.getAgentId(), agent == null ? null : agent.getRagConfig(), content,
                recent.isEmpty() ? recent : recent.subList(0, recent.size() - 1),
                userId, conversationId);
        if (!rag.callLlm()) {
            // Pipeline tat buoc call_llm: khong goi nha cung cap -> khong co usage thuong nguon, khong
            // tru credit, khong ghi usage_logs (CLAUDE.md muc 5). Chi tra nguon cac doan tim duoc.
            Message retrievalOnly = recordRetrievalOnlyTurn(
                    conversationId, ReferenceContext.citations(rag.chunks()), ragSources(rag.chunks()), rag.grounded());
            emitSuccess(emitter, retrievalOnly.getContent(), retrievalOnly);
            return;
        }
        // detect_language: them cau huong dan ngon ngu vao system prompt (null thi khong doi gi).
        String systemPrompt = rag.languageHint() == null ? instructions
                : instructions == null || instructions.isBlank() ? rag.languageHint()
                : instructions + "\n\n" + rag.languageHint();
        List<ChatTurn> turns = ChatTurn.withSystemPrompt(
                systemPrompt, ChatTurn.withReferenceContext(rag.referenceContext(), history));

        String model = chatProxyProperties.effectiveDefaultModel();
        RoutingProxy activeProxy = RoutingProxy.valueOf(chatProxyProperties.getActiveProxy());

        long start = System.currentTimeMillis();
        ChatCompletionResult result;
        try {
            result = proxyChatClient.complete(model, turns);
        } catch (ProxyChatException e) {
            int elapsed = (int) (System.currentTimeMillis() - start);
            // TASK-67: thong diep loi truoc day chi di qua SSE roi mat - DB khong co cot nao giu
            // no. Ghi log de luot loi luon de lai dau vet, ke ca khi khong ai doc SSE.
            log.warn("Chat provider error: proxy={} model={} conversation={} elapsedMs={}: {}",
                    activeProxy, model, conversationId, elapsed, e.getMessage());
            self.recordFailedTurn(conversationId, model, activeProxy, elapsed);
            emitError(emitter, "Chat provider error: " + e.getMessage());
            return;
        }

        // Hop dong tra loi: grounded, nguon va goi y chot SAU khi co cau tra loi, theo dong STATUS (AnswerContract).
        // Ca cau tra loi da co truoc khi gui SSE (khong stream tung token), nen nguoi dung khong thay dong STATUS.
        Boolean grounded = rag.grounded();
        AnswerStatus answerStatus = null;
        MessageSuggestions suggestions = null;
        List<RagSource> sources = rag.referenceContext() == null ? null : ragSources(rag.chunks());
        if (ReferenceContext.requiresStatus(rag.referenceContext())) {
            AnswerContract.Resolution resolution = AnswerContract.resolve(result.content(), rag.grounded());
            result = result.withContent(resolution.content());
            answerStatus = resolution.status();
            grounded = resolution.grounded();
            RagConfig ragConfig = agent == null ? null : agent.getRagConfig();
            if (answerStatus == AnswerStatus.INSUFFICIENT_EVIDENCE) {
                sources = null;
                suggestions = suggestions(ragConfig, content,
                        rag.chunks().isEmpty() ? rag.nearestLow() : rag.chunks());
            } else if (answerStatus == AnswerStatus.PARTIAL && RagPipeline.webSearchEnabled(ragConfig)) {
                suggestions = new MessageSuggestions(content, List.of());
            }
        }

        try {
            Message assistantMessage = recordSuccessfulTurnWithRetry(
                    userId, conversationId, model, activeProxy, result, sources, grounded, answerStatus, suggestions);
            emitSuccess(emitter, result.content(), assistantMessage);
            // K2: agent bat recall_memory -> rut thong tin ben ve nguoi dung tu luot nay, chay nen sau khi da tra loi.
            if (userMemoryService != null && UserMemoryService.enabledFor(agent == null ? null : agent.getRagConfig())) {
                userMemoryService.afterTurn(userId, conversation.getAgentId(), content, result.content(),
                        assistantMessage.getId());
            }
        } catch (InsufficientCreditException e) {
            emitError(emitter, "Insufficient credit balance");
        }
    }

    // TASK-56 (load test 27/10): cung 1 nguoi dung chat song song -> ~50% luot loi "Row was updated or
    // deleted by another transaction". Retry trong CreditService KHONG cuu duoc o day: debit chay ben
    // trong transaction cua recordSuccessfulTurn, nen ca 3 lan thu deu nam trong CUNG transaction da
    // bi danh dau rollback va van doc so du cu -> chac chan thua lai. Te hon: LLM DA duoc goi (ton
    // tien nha cung cap) ma khong ghi usage_logs, khong tru credit. Retry phai o tang nay: moi lan la
    // mot transaction MOI qua proxy `self`, doc lai so du moi nhat; tru credit + ghi log van nguyen tu.
    private Message recordSuccessfulTurnWithRetry(
            UUID userId, UUID conversationId, String model, RoutingProxy activeProxy, ChatCompletionResult result,
            List<RagSource> sources, Boolean grounded, AnswerStatus answerStatus, MessageSuggestions suggestions) {
        for (int attempt = 1; ; attempt++) {
            try {
                return self.recordSuccessfulTurn(
                        userId, conversationId, model, activeProxy, result, sources, grounded, answerStatus,
                        suggestions);
            } catch (ObjectOptimisticLockingFailureException e) {
                if (attempt >= BILLING_MAX_ATTEMPTS) {
                    log.warn("Billing gave up after {} optimistic-lock conflicts: user={} conversation={}",
                            attempt, userId, conversationId);
                    // TASK-70: LLM DA tra loi (ton tien nha cung cap) nhung khong tru duoc credit.
                    // Van ghi usage_logs status=error kem cost_upstream de chi phi khong bien mat khoi
                    // DB (CLAUDE.md muc 5: khong tinh cho user, nhung ghi log rieng). KHONG tru vi.
                    try {
                        self.recordAbandonedBillingTurn(conversationId, activeProxy, result);
                    } catch (RuntimeException logError) {
                        log.error("Could not record abandoned billing turn: conversation={}", conversationId, logError);
                    }
                    throw e;
                }
                // Cho ngau nhien, tang dan: retry ngay lap tuc thi cac luong tranh chap dam vao nhau
                // lai lan nua (do 27/10: 20 luong, khong cho -> 11/20 thua ca 5 lan).
                backoff(attempt);
            }
        }
    }

    private static void backoff(int attempt) {
        long ceilingMs = Math.min(BILLING_BACKOFF_CAP_MS, BILLING_BACKOFF_BASE_MS << attempt);
        try {
            Thread.sleep(java.util.concurrent.ThreadLocalRandom.current().nextLong(ceilingMs + 1));
        } catch (InterruptedException ie) {
            Thread.currentThread().interrupt();
        }
    }

    // Ghi Message + tru credit + log usage_logs/routing_decisions trong CUNG 1
    // transaction: neu debit that bai (khong du credit), toan bo rollback -
    // dung yeu cau CLAUDE.md muc 5 "billing chi tinh khi co usage that... khong
    // luu usage/routing thanh cong khi khong tru duoc credit".
    @Transactional
    protected Message recordSuccessfulTurn(
            UUID userId, UUID conversationId, String requestedModel, RoutingProxy activeProxy,
            ChatCompletionResult result, List<RagSource> sources, Boolean grounded, AnswerStatus answerStatus,
            MessageSuggestions suggestions) {
        Message assistantMessage = new Message();
        assistantMessage.setRagSources(sources);
        assistantMessage.setGrounded(grounded);
        assistantMessage.setAnswerStatus(answerStatus);
        assistantMessage.setSuggestions(suggestions);
        assistantMessage.setConversationId(conversationId);
        assistantMessage.setRole(MessageRole.assistant);
        assistantMessage.setContent(result.content());
        assistantMessage.setModelUsed(result.model());
        assistantMessage.setLatencyMs(result.latencyMs());
        assistantMessage = messageRepository.saveAndFlush(assistantMessage);

        LlmProvider provider = inferProvider(result.model());
        BigDecimal costUpstream = BigDecimal.ZERO;
        long credit = 0;

        BigDecimal inputPrice = unitPrice(provider, result.model(), UnitType.token_input);
        BigDecimal outputPrice = unitPrice(provider, result.model(), UnitType.token_output);
        BigDecimal inputMarkup = unitMarkup(provider, result.model(), UnitType.token_input);
        BigDecimal outputMarkup = unitMarkup(provider, result.model(), UnitType.token_output);

        if (result.tokenInput() != null) {
            costUpstream = costUpstream.add(inputPrice.multiply(BigDecimal.valueOf(result.tokenInput())));
            credit += ceilCredit(result.tokenInput(), inputMarkup);
        }
        if (result.tokenOutput() != null) {
            costUpstream = costUpstream.add(outputPrice.multiply(BigDecimal.valueOf(result.tokenOutput())));
            credit += ceilCredit(result.tokenOutput(), outputMarkup);
        }
        // H5: phi search cua nha cung cap chi vao cost_upstream, KHONG vao credit (credit chi theo token).
        costUpstream = costUpstream.add(searchFee(result));

        creditService.debit(
                userId, credit, CreditTxType.usage_deduct, assistantMessage.getId(), null,
                "Chat usage for model " + result.model());

        assistantMessage.setCreditCharged((int) credit);
        assistantMessage = messageRepository.saveAndFlush(assistantMessage);

        UsageLog usageLog = new UsageLog();
        usageLog.setMessageId(assistantMessage.getId());
        usageLog.setProvider(provider);
        usageLog.setModel(result.model());
        usageLog.setTokenInput(result.tokenInput());
        usageLog.setTokenOutput(result.tokenOutput());
        usageLog.setCostUpstream(costUpstream);
        usageLog.setRevenueCredit(BigDecimal.valueOf(credit));
        usageLog.setLatencyMs(result.latencyMs());
        usageLog.setStatus(UsageStatus.success);
        usageLogRepository.saveAndFlush(usageLog);

        RoutingDecision routingDecision = new RoutingDecision();
        routingDecision.setMessageId(assistantMessage.getId());
        routingDecision.setProxyName(activeProxy);
        routingDecision.setSelectedModel(result.model());
        routingDecision.setPredictedCost(costUpstream);
        routingDecision.setTokenInput(result.tokenInput());
        routingDecision.setTokenOutput(result.tokenOutput());
        routingDecision.setLatencyMs(result.latencyMs());
        routingDecisionRepository.saveAndFlush(routingDecision);

        return assistantMessage;
    }

    // Loi tu proxy: van phai ghi log theo CLAUDE.md muc 2 ("moi luot goi phai
    // ghi vao routing_decisions"), nhung KHONG tru credit (muc 5).
    @Transactional
    protected void recordFailedTurn(UUID conversationId, String requestedModel, RoutingProxy activeProxy, int elapsedMs) {
        Message assistantMessage = new Message();
        assistantMessage.setConversationId(conversationId);
        assistantMessage.setRole(MessageRole.assistant);
        assistantMessage.setContent(null);
        assistantMessage.setModelUsed(requestedModel);
        assistantMessage.setLatencyMs(elapsedMs);
        assistantMessage = messageRepository.saveAndFlush(assistantMessage);

        UsageLog usageLog = new UsageLog();
        usageLog.setMessageId(assistantMessage.getId());
        usageLog.setProvider(inferProvider(requestedModel));
        usageLog.setModel(requestedModel);
        usageLog.setLatencyMs(elapsedMs);
        usageLog.setStatus(UsageStatus.error);
        usageLogRepository.saveAndFlush(usageLog);

        RoutingDecision routingDecision = new RoutingDecision();
        routingDecision.setMessageId(assistantMessage.getId());
        routingDecision.setProxyName(activeProxy);
        routingDecision.setSelectedModel(requestedModel);
        routingDecision.setPredictedCost(BigDecimal.ZERO);
        routingDecision.setLatencyMs(elapsedMs);
        routingDecisionRepository.saveAndFlush(routingDecision);
    }

    // TASK-70: luot LLM da tra loi nhung bo cuoc tru credit (qua BILLING_MAX_ATTEMPTS lan xung dot vi).
    // Ghi tin nhan (khong noi dung - nguoi dung nhan loi, khong nhan cau tra loi), usage_logs
    // status=error kem cost_upstream that, routing_decisions (CLAUDE.md muc 2: moi luot goi phai ghi).
    // credit_charged/revenue_credit = 0: KHONG tru vi nguoi dung.
    @Transactional
    protected void recordAbandonedBillingTurn(UUID conversationId, RoutingProxy activeProxy, ChatCompletionResult result) {
        Message assistantMessage = new Message();
        assistantMessage.setConversationId(conversationId);
        assistantMessage.setRole(MessageRole.assistant);
        assistantMessage.setContent(null);
        assistantMessage.setModelUsed(result.model());
        assistantMessage.setLatencyMs(result.latencyMs());
        assistantMessage = messageRepository.saveAndFlush(assistantMessage);

        LlmProvider provider = inferProvider(result.model());
        BigDecimal costUpstream = upstreamCost(provider, result.model(), result.tokenInput(), result.tokenOutput())
                .add(searchFee(result));

        UsageLog usageLog = new UsageLog();
        usageLog.setMessageId(assistantMessage.getId());
        usageLog.setProvider(provider);
        usageLog.setModel(result.model());
        usageLog.setTokenInput(result.tokenInput());
        usageLog.setTokenOutput(result.tokenOutput());
        usageLog.setCostUpstream(costUpstream);
        usageLog.setRevenueCredit(BigDecimal.ZERO);
        usageLog.setLatencyMs(result.latencyMs());
        usageLog.setStatus(UsageStatus.error);
        usageLogRepository.saveAndFlush(usageLog);

        RoutingDecision routingDecision = new RoutingDecision();
        routingDecision.setMessageId(assistantMessage.getId());
        routingDecision.setProxyName(activeProxy);
        routingDecision.setSelectedModel(result.model());
        routingDecision.setPredictedCost(costUpstream);
        routingDecision.setTokenInput(result.tokenInput());
        routingDecision.setTokenOutput(result.tokenOutput());
        routingDecision.setLatencyMs(result.latencyMs());
        routingDecisionRepository.saveAndFlush(routingDecision);
    }

    // Cung cong thuc cost_upstream voi recordSuccessfulTurn: token x gia theo tung dong model_pricing.
    private BigDecimal upstreamCost(LlmProvider provider, String model, Integer tokenInput, Integer tokenOutput) {
        BigDecimal cost = BigDecimal.ZERO;
        if (tokenInput != null) {
            cost = cost.add(unitPrice(provider, model, UnitType.token_input).multiply(BigDecimal.valueOf(tokenInput)));
        }
        if (tokenOutput != null) {
            cost = cost.add(unitPrice(provider, model, UnitType.token_output).multiply(BigDecimal.valueOf(tokenOutput)));
        }
        return cost;
    }

    private BigDecimal searchFee(ChatCompletionResult result) {
        return result.searchCalls() <= 0 ? BigDecimal.ZERO
                : BigDecimal.valueOf(webSearchProperties.getFeeUsd()).multiply(BigDecimal.valueOf(result.searchCalls()));
    }

    // Luu y: ModelPricingRepository.findFirstByProviderAndModelAndEffectiveFrom...
    // KHONG loc theo unit_type (token_input/token_output la 2 dong rieng), nen
    // khong the dung truc tiep de tra ve dung dong - phai tu loc bang
    // findByUnitType ben duoi.
    private BigDecimal unitPrice(LlmProvider provider, String model, UnitType unitType) {
        return findByUnitType(provider, model, unitType)
                .map(ModelPricing::getPriceUsdPerUnit)
                .orElse(BigDecimal.ZERO);
    }

    private BigDecimal unitMarkup(LlmProvider provider, String model, UnitType unitType) {
        return findByUnitType(provider, model, unitType)
                .map(ModelPricing::getCreditMarkupMultiplier)
                .orElse(new BigDecimal("1.5"));
    }

    private java.util.Optional<ModelPricing> findByUnitType(LlmProvider provider, String model, UnitType unitType) {
        return modelPricingRepository.findByProvider(provider).stream()
                .filter(p -> p.getModel().equals(model) && p.getUnitType() == unitType)
                .filter(p -> !p.getEffectiveFrom().isAfter(Instant.now()))
                .max(java.util.Comparator.comparing(ModelPricing::getEffectiveFrom));
    }

    // credit = ceil(token_upstream x credit_markup_multiplier) - CLAUDE.md muc 4.
    private long ceilCredit(int tokens, BigDecimal markup) {
        return BigDecimal.valueOf(tokens).multiply(markup).setScale(0, RoundingMode.CEILING).longValue();
    }

    private LlmProvider inferProvider(String model) {
        if (model == null) {
            return LlmProvider.openai;
        }
        String m = model.toLowerCase();
        if (m.startsWith("claude")) {
            return LlmProvider.anthropic;
        }
        if (m.startsWith("gemini")) {
            return LlmProvider.google;
        }
        return LlmProvider.openai;
    }

    // TASK-80: luot tra loi cua pipeline "chi truy hoi" (call_llm tat). credit_charged = 0.
    private Message recordRetrievalOnlyTurn(
            UUID conversationId, String content, List<RagSource> sources, Boolean grounded) {
        Message message = new Message();
        message.setRagSources(sources);
        message.setGrounded(grounded);
        message.setConversationId(conversationId);
        message.setRole(MessageRole.assistant);
        message.setContent(content);
        message.setModelUsed("retrieval-only");
        message.setCreditCharged(0);
        message.setLatencyMs(0);
        return messageRepository.saveAndFlush(message);
    }

    // Audit nguon truy hoi: chi dinh danh doan (file, so doan, khoang cach), khong chua noi dung. Rong -> null.
    private static List<RagSource> ragSources(List<RetrievedChunk> chunks) {
        if (chunks == null || chunks.isEmpty()) {
            return null;
        }
        return chunks.stream()
                .map(c -> new RagSource(c.getSourceFile(), c.getChunkIndex(), c.getDistance(),
                        c instanceof AttachmentChunk ? RagSource.ORIGIN_CONVERSATION : null))
                .toList();
    }

    // H5: goi y kem cau tu choi. Cau hoi goi y ton 1 luot gpt-4o-mini, chi ghi log (khong tru credit, nhu
    // rewrite_query); loi thi van giu nut tim web.
    private MessageSuggestions suggestions(RagConfig config, String question, List<RetrievedChunk> nearest) {
        String webQuery = RagPipeline.webSearchEnabled(config) ? question : null;
        List<String> questions = List.of();
        List<String> excerpts = nearest == null ? List.of() : nearest.stream()
                .limit(SUGGEST_EXCERPTS)
                .map(c -> truncate(c.getChunkText(), SUGGEST_EXCERPT_CHARS))
                .toList();
        if (aiServiceClient != null && !excerpts.isEmpty()) {
            try {
                SuggestedQuestions suggested = aiServiceClient.suggestQuestions(question, excerpts);
                if (suggested != null && suggested.questions() != null) {
                    questions = suggested.questions().stream()
                            .filter(q -> q != null && !q.isBlank())
                            .map(q -> truncate(q.strip(), SUGGESTION_MAX_CHARS))
                            .limit(2)
                            .toList();
                    log.info("RAG suggest_questions: prompt_tokens={} completion_tokens={}",
                            suggested.promptTokens(), suggested.completionTokens());
                }
            } catch (RuntimeException e) {
                log.warn("RAG suggest_questions failed, keeping web search only", e);
            }
        }
        return webQuery == null && questions.isEmpty() ? null : new MessageSuggestions(webQuery, questions);
    }

    private static String truncate(String text, int max) {
        return text == null ? "" : text.length() <= max ? text : text.substring(0, max);
    }

    // H5: cau hoi dang cho dong y tim web, hoac null. Chi tinh cau tra loi NGAY truoc do.
    private String offeredWebSearch(Conversation conversation, String content) {
        if (!WebSearchConsent.matches(content)) {
            return null;
        }
        MessageSuggestions last = messageRepository
                .findFirstByConversationIdAndRoleOrderByCreatedAtDesc(conversation.getId(), MessageRole.assistant)
                .map(Message::getSuggestions)
                .orElse(null);
        if (last == null || last.webSearchQuery() == null) {
            return null;
        }
        // Creator co the vua tat module: khi do "ok" la tin nhan thuong.
        RagConfig config = agentRepository.findById(conversation.getAgentId()).map(Agent::getRagConfig).orElse(null);
        return RagPipeline.webSearchEnabled(config) ? last.webSearchQuery() : null;
    }

    // H5: luot "Tim tren web". KHONG chay pipeline RAG: tim web roi dua doan trich cho model chat thuong,
    // nguon la cac trang tim duoc.
    // question khac null = nguoi dung chi go "ok": luu dung cau ho go, nhung gui model cau hoi can tim.
    private void doWebSearch(
            UUID conversationId, UUID userId, String content, String question, SseEmitter emitter) {
        Conversation conversation = conversationService.getOwned(conversationId, userId); // ABAC check
        Agent agent = agentRepository.findById(conversation.getAgentId()).orElse(null);
        if (!RagPipeline.webSearchEnabled(agent == null ? null : agent.getRagConfig())) {
            emitError(emitter, "This agent does not offer web search");
            return;
        }
        // Chan TRUOC khi goi: tim web va goi model roi moi thay thieu credit la mat tien that.
        if (creditService.getWalletOrThrow(userId).getBalance() < webSearchProperties.getMinBalance()) {
            emitError(emitter, "Insufficient credit balance: a web search needs at least "
                    + webSearchProperties.getMinBalance() + " credit");
            return;
        }

        Message userMessage = new Message();
        userMessage.setConversationId(conversationId);
        userMessage.setRole(MessageRole.user);
        userMessage.setContent(content);
        messageRepository.saveAndFlush(userMessage);

        String query = question != null ? question : WEB_PREFIX.matcher(content).replaceFirst("");
        List<WebResult> results;
        try {
            results = webSearchClient.search(query);
        } catch (WebSearchException e) {
            log.warn("Web search failed: conversation={}: {}", conversationId, e.getMessage());
            emitError(emitter, "Web search is unavailable right now");
            return;
        }
        if (results.isEmpty()) {
            emitError(emitter, "The web search returned no results");
            return;
        }

        List<ChatTurn> history = new ArrayList<>(memoryService.promptHistory(conversationId));
        if (question != null) {
            history.set(history.size() - 1, new ChatTurn("user", query));
        }
        List<ChatTurn> turns = ChatTurn.withSystemPrompt(
                agent.getInstructions(),
                ChatTurn.withReferenceContext(ReferenceContext.webResults(results), history));
        String model = chatProxyProperties.effectiveDefaultModel();
        RoutingProxy activeProxy = RoutingProxy.valueOf(chatProxyProperties.getActiveProxy());

        long start = System.currentTimeMillis();
        ChatCompletionResult result;
        try {
            result = proxyChatClient.complete(model, turns).withSearchCalls(1);
        } catch (ProxyChatException e) {
            int elapsed = (int) (System.currentTimeMillis() - start);
            log.warn("Chat provider error on web turn: proxy={} model={} conversation={} elapsedMs={}: {}",
                    activeProxy, model, conversationId, elapsed, e.getMessage());
            self.recordFailedTurn(conversationId, model, activeProxy, elapsed);
            emitError(emitter, "Chat provider error: " + e.getMessage());
            return;
        }

        List<RagSource> sources = results.stream().map(r -> RagSource.web(r.title(), r.url())).toList();
        try {
            Message assistantMessage = recordSuccessfulTurnWithRetry(
                    userId, conversationId, model, activeProxy, result, sources, null, null, null);
            emitSuccess(emitter, result.content(), assistantMessage);
        } catch (InsufficientCreditException e) {
            emitError(emitter, "Insufficient credit balance");
        }
    }

    private void emitSuccess(SseEmitter emitter, String content, Message assistantMessage) {
        try {
            emitter.send(SseEmitter.event().name("chunk").data(Map.of("delta", content)));
            if (assistantMessage.getRagSources() != null || assistantMessage.getGrounded() != null
                    || assistantMessage.getAnswerStatus() != null) {
                // {sources, grounded, answer_status}: khong du bang chung thi khong co nguon.
                Map<String, Object> payload = new java.util.LinkedHashMap<>();
                payload.put("sources", assistantMessage.getRagSources() == null ? List.of() : assistantMessage.getRagSources());
                payload.put("grounded", assistantMessage.getGrounded());
                payload.put("answer_status", assistantMessage.getAnswerStatus());
                emitter.send(SseEmitter.event().name("sources").data(payload));
            }
            emitter.send(SseEmitter.event().name("done").data(Map.of("message", MessageResponse.from(assistantMessage))));
            emitter.complete();
        } catch (Exception e) {
            // The emitter may already be closed/timed-out (e.g. a slow LLM
            // call) - swallow rather than rethrow, or an uncaught exception
            // here corrupts the whole request (Content-Type is already
            // committed as text/event-stream, so Spring's generic error
            // handler can't write a JSON body over it and the connection
            // breaks uncleanly instead of just ending the SSE stream).
            safeCompleteWithError(emitter, e);
        }
    }

    private void emitError(SseEmitter emitter, String message) {
        try {
            emitter.send(SseEmitter.event().name("error").data(Map.of("message", message)));
            emitter.complete();
        } catch (Exception e) {
            safeCompleteWithError(emitter, e);
        }
    }

    private void safeCompleteWithError(SseEmitter emitter, Exception e) {
        try {
            emitter.completeWithError(e);
        } catch (Exception ignored) {
            // Emitter already completed one way or another - nothing left to do.
        }
    }
}
