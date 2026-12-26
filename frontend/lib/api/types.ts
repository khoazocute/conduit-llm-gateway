export type UserRole = "admin" | "creator" | "user";

/** Role a person may pick at sign-up (D8). "admin" is never self-selectable. */
export type SignupRole = Exclude<UserRole, "admin">;
export type UserStatus = "active" | "banned";
export type AgentType = "text";
export type AgentStatus =
  | "draft"
  | "pending"
  | "approved"
  | "rejected"
  | "published"
  | "unpublished";

export interface User {
  id: string;
  email: string;
  full_name: string | null;
  avatar_url: string | null;
  role: UserRole;
  status: UserStatus;
  email_verified: boolean;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  expires_in: number;
  user: User;
}

export interface Agent {
  id: string;
  creator_id: string;
  title: string;
  introduction: string | null;
  /**
   * D8 system prompt. Present ("" when unset) ONLY when the viewer is the owner or an admin;
   * absent on public responses. `undefined` therefore means "not allowed to see it".
   */
  instructions?: string;
  agent_type: AgentType;
  price_vnd: number;
  default_credit_granted: number;
  status: AgentStatus;
  reject_reason: string | null;
  created_at: string;
  updated_at: string;
}

export interface PageMeta {
  page: number;
  size: number;
  total_elements: number;
  total_pages: number;
}

export interface AgentListResponse {
  items: Agent[];
  page: PageMeta;
}

export interface UserListResponse {
  items: User[];
  page: PageMeta;
}

export interface ApiError {
  error: string;
  message: string;
  details?: Record<string, unknown> | null;
}

export interface CreditWallet {
  id: string;
  user_id: string;
  balance: number;
  updated_at: string;
}

export type CreditTxType = "purchase_grant" | "usage_deduct" | "topup" | "refund_deduct";

export interface CreditTransaction {
  id: string;
  wallet_id: string;
  type: CreditTxType;
  amount: number;
  related_message_id: string | null;
  related_purchase_id: string | null;
  description: string | null;
  created_at: string;
}

export interface CreditTransactionListResponse {
  items: CreditTransaction[];
  page: PageMeta;
}

export type PaymentMethod = "vnpay" | "mock";
export type PaymentStatus = "pending" | "paid" | "failed" | "refunded";

export interface AgentPurchase {
  id: string;
  user_id: string;
  agent_id: string;
  amount_vnd: number;
  default_credit_granted: number;
  payment_method: PaymentMethod;
  payment_status: PaymentStatus;
  transaction_ref: string;
  paid_at: string | null;
  created_at: string;
}

export interface CreatePurchaseResponse {
  purchase: AgentPurchase;
  redirect_url: string | null;
}

export type LlmProvider = "openai" | "anthropic" | "google";
export type ApiKeyStatus = "active" | "rate_limited" | "disabled";

export interface ApiKey {
  id: string;
  provider: LlmProvider;
  status: ApiKeyStatus;
  priority: number;
  last_used_at: string | null;
  created_at: string;
}

export type UnitType = "token_input" | "token_output" | "image_generation" | "web_search_call";

export interface Conversation {
  id: string;
  user_id: string;
  agent_id: string;
  title: string | null;
  created_at: string;
  updated_at: string;
}

export interface ConversationListResponse {
  items: Conversation[];
  page: PageMeta;
}

export type MessageRole = "user" | "assistant";

/** One retrieved chunk that fed an answer (identifiers only, never the chunk text). */
export interface RagSource {
  source_file: string;
  /** null for web sources. */
  chunk_index: number | null;
  distance: number | null;
  /**
   * K3: "conversation" = a file the user attached to this chat; H5: "web" = a page cited by a web search
   * (source_file is its title); absent = the agent's own documents.
   */
  origin?: "conversation" | "web";
  /** H5: only for web sources. */
  url?: string;
}

/** H5: chips offered under an "my documents do not cover this" answer. */
export interface MessageSuggestions {
  /** The original question; absent when the agent has the web_search module off. */
  web_search_query?: string;
  /** Follow-up questions the agent's documents may answer (can be empty). */
  questions: string[];
}

export interface ChatMessage {
  id: string;
  conversation_id: string;
  role: MessageRole;
  content: string | null;
  credit_charged: number | null;
  model_used: string | null;
  latency_ms: number | null;
  rag_sources?: RagSource[] | null;
  /**
   * V8: true = answered from relevant documents; false = the agent said its documents do not cover the question;
   * null = no RAG, or a greeting / memory answer.
   */
  grounded?: boolean | null;
  /** Status the answer declared about its evidence, checked by the backend; null when no documents were used. */
  answer_status?: AnswerStatus | null;
  suggestions?: MessageSuggestions | null;
  created_at: string;
}

/** Self-reported by the model, not verified against the passages. UNKNOWN = no valid status: never treat it as answered. */
export type AnswerStatus = "ANSWERED" | "PARTIAL" | "INSUFFICIENT_EVIDENCE" | "UNKNOWN";

/** SSE "sources" event, sent right before "done" when RAG was used. */
export interface ChatSourcesEvent {
  sources: RagSource[];
  grounded: boolean | null;
  answer_status?: AnswerStatus | null;
}

/** K2: GET /agents/{id}/memories - what the agent remembers about the signed-in user. */
export interface UserMemory {
  id: string;
  content: string;
  created_at: string;
  updated_at: string;
}

export interface MessageListResponse {
  items: ChatMessage[];
  page: PageMeta;
}

export interface ModelPricing {
  id: string;
  provider: LlmProvider;
  model: string;
  unit_type: UnitType;
  price_usd_per_unit: number;
  credit_markup_multiplier: number;
  effective_from: string;
  created_at: string;
}

export interface PurchasedAgent {
  agent: Agent;
  purchase: AgentPurchase;
}

export interface PurchasedAgentListResponse {
  items: PurchasedAgent[];
  page: PageMeta;
}

/** TASK-79 (Flyway V4): RAG config of an agent. Must match backend RagConfigOptions. */
export type KbType = "vector" | "graph" | "hybrid";

/**
 * Must equal the strings the ai-service chunker accepts (chunking.METHOD_PARAMS + "auto").
 * "auto" (K4): the ai-service picks "structure" for documents with clear headings, otherwise "fixed".
 */
export const CHUNKING_METHODS = ["auto", "fixed", "recursive", "structure", "semantic"] as const;
export type ChunkingMethod = (typeof CHUNKING_METHODS)[number];

/** Pipeline modules (D21), in canonical order; the creator can reorder them. Must match backend RagConfigOptions. */
export const PIPELINE_STEPS = [
  "detect_language",
  "rewrite_query",
  "recall_memory",
  "retrieve",
  "filter_relevance",
  "build_context",
  "web_search",
  "call_llm",
] as const;
export type PipelineStepName = (typeof PIPELINE_STEPS)[number];

/** Module params (backend RagConfigOptions.STEP_PARAMS). */
export type PipelineParams = Record<string, number | boolean>;

export interface RagPipelineStep {
  step: PipelineStepName;
  enabled: boolean;
  params?: PipelineParams | null;
}

/** Params per method (backend RagConfigOptions.CHUNKING_PARAMS): semantic has no overlap. */
export interface ChunkingParams {
  chunk_size?: number;
  overlap?: number;
  min_size?: number;
  buffer?: number;
  breakpoint_percentile?: number;
  /** K2b: embed "document title > headings" before each chunk's text; changing it needs a re-upload. */
  metadata_prefix?: boolean;
}

export interface RagConfig {
  kb_type: KbType;
  chunking: { method: ChunkingMethod; params: ChunkingParams };
  top_k: number;
  pipeline: RagPipelineStep[];
}

/** Uploaded knowledge file (POST/GET /agents/{id}/knowledge-base). Chunking + embedding run in the background. */
export type KbStatus = "processing" | "ready" | "failed";

export interface KnowledgeBaseFile {
  id: string;
  agent_id: string;
  file_name: string;
  file_url: string;
  status: KbStatus;
  created_at: string;
  /** K4 (Flyway V9): store + chunking fixed at upload; null for files uploaded before V9. */
  chunking_used: ChunkingUsed | null;
}

export interface ChunkingUsed {
  kb_type: KbType;
  /** Method of the RAG config at upload time; absent = agent had no RAG config (ai-service default). */
  requested_method?: ChunkingMethod;
  /** Chunker that actually ran ("auto" resolved); absent until the file is ready. */
  method?: Exclude<ChunkingMethod, "auto">;
  params: ChunkingParams;
}

export interface RagConfigResponse {
  agent_id: string;
  /** null = the agent does not use RAG. */
  rag_config: RagConfig | null;
  /** System-wide pgvector index method, read-only for creators. */
  index_method: string;
}
