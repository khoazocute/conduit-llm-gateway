import hmac
import json
import logging
import os

from fastapi import Body, FastAPI, File, Form, Header, HTTPException, UploadFile

from chunk_context import chunk_prefix, document_title, index_text
from chunking import AUTO_METHOD, DEFAULT_METHOD, Chunk, chunk, min_semantic_chunks, normalize, resolve_method
from graph import EXTRACT_MAX_TOKENS_DEFAULT, GraphError, GraphStore, extract_graph
from ingest import DocumentError, EmbeddingError, embed, extract_text
from memory import MemoryLLMError, extract_memories, summarize
from query_analysis import QueryAnalysisError, rewrite_query
from suggestions import SuggestionError, suggest_questions

logger = logging.getLogger("ai-service")

app = FastAPI(title="Conduit AI Service")


def _setting(name: str, default: str) -> str:
    # Đọc lúc gọi (không phải lúc import) để test đổi được bằng biến môi trường.
    return os.getenv(name, default)


def _int_setting(name: str, default: int) -> int:
    return int(_setting(name, str(default)))


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


def _require_internal_token(x_internal_token: str | None) -> None:
    expected_token = _setting("AI_SERVICE_TOKEN", "dev-only-ai-service-token")
    if not hmac.compare_digest((x_internal_token or "").encode(), expected_token.encode()):
        raise HTTPException(status_code=401, detail="Invalid internal token")


def _embed(texts: list[str]) -> tuple[str, list[list[float]], int | None]:
    model = _setting("EMBEDDING_MODEL", "text-embedding-3-small")
    try:
        vectors, prompt_tokens = embed(
            texts,
            base_url=_setting("LITELLM_BASE_URL", "http://127.0.0.1:4000/v1"),
            api_key=_setting("LITELLM_MASTER_KEY", "sk-1234"),
            model=model,
        )
    except EmbeddingError as exc:
        logger.warning("Embedding failed: %s", exc)
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return model, vectors, prompt_tokens


def _batches(texts: list[str]) -> list[list[str]]:
    """Chia lô theo 2 giới hạn của OpenAI embeddings: <= 2.048 đầu vào và <= 300.000 token mỗi request.
    OpenAI kiểm giới hạn token bằng ước lượng `số byte UTF-8 / 4` TRƯỚC khi xử lý (đo 02/12: lô 1.217.724 byte
    bị báo "Requested 304431 tokens"), nên chia theo byte. Mặc định 600.000 byte (~150.000 token theo cách ước đó,
    bằng một nửa giới hạn) để chừa biên. Số token thật cũng dưới giới hạn: đo bằng tiktoken cl100k_base (04/12) trên
    dữ liệu TASK-76, tiếng Việt (MLQA-vi) 0,36 token/byte, tiếng Anh (Qasper, ConditionalQA, NQ) 0,21-0,24, tức
    lô 600.000 byte ~ 214.000 token tiếng Việt."""
    max_items = _int_setting("EMBED_BATCH_SIZE", 2048)
    max_bytes = _int_setting("EMBED_BATCH_BYTES", 600_000)
    batches: list[list[str]] = []
    current: list[str] = []
    current_bytes = 0
    for text in texts:
        size = len(text.encode("utf-8"))
        if current and (len(current) >= max_items or current_bytes + size > max_bytes):
            batches.append(current)
            current, current_bytes = [], 0
        current.append(text)
        current_bytes += size
    if current:
        batches.append(current)
    return batches


def _embed_batched(texts: list[str]) -> tuple[str, list[list[float]], int | None, int]:
    """Như `_embed` nhưng chia lô; trả thêm số request. prompt_tokens = None nếu có lô không báo usage."""
    if not texts:
        model, vectors, tokens = _embed(texts)
        return model, vectors, tokens, 1
    model, vectors, total, calls = "", [], 0, 0
    for batch in _batches(texts):
        model, batch_vectors, tokens = _embed(batch)
        vectors.extend(batch_vectors)
        total = None if total is None or tokens is None else total + tokens
        calls += 1
    return model, vectors, total, calls


class _BatchedEmbedder:
    """embed_fn cho chunker ngữ nghĩa: chia lô (xem `_batches`)
    và cộng dồn token để báo cáo chi phí cắt đoạn riêng với chi phí embedding đoạn."""

    def __init__(self) -> None:
        self.prompt_tokens = 0
        self.calls = 0

    def __call__(self, texts: list[str]) -> list[list[float]]:
        _, vectors, tokens, calls = _embed_batched(texts)
        self.prompt_tokens += tokens or 0
        self.calls += calls
        return vectors


def _read_document(file: UploadFile) -> str:
    max_bytes = _int_setting("MAX_FILE_BYTES", 5 * 1024 * 1024)
    data = file.file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(status_code=413, detail="File too large")
    try:
        return extract_text(file.filename or "", data)
    except DocumentError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _parse_params(method: str, params: str) -> dict:
    try:
        parsed = json.loads(params or "{}")
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail="Field 'params' must be a JSON object") from exc
    if not isinstance(parsed, dict):
        raise HTTPException(status_code=422, detail="Field 'params' must be a JSON object")
    if method == "fixed" and not parsed:
        # Hành vi cũ của /chunk-embed: kích thước lấy từ biến môi trường.
        parsed = {"size": _int_setting("CHUNK_SIZE", 1000), "overlap": _int_setting("CHUNK_OVERLAP", 0)}
    return parsed


def _resolve_method(text: str, method: str, params: str) -> str:
    """K4: `auto` -> chunker thật cho văn bản này (chunking.detect_structure). Gọi TRƯỚC `_parse_params` để khi
    auto chọn `fixed` mà không có tham số thì vẫn dùng kích thước từ biến môi trường như hành vi cũ."""
    if method != AUTO_METHOD:
        return method
    try:
        return resolve_method(text, method, _parse_params(method, params))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _chunk_document(
    text: str, method: str, params: dict, max_chunks: int | None = None, label: str = "limit"
) -> tuple[list[Chunk], _BatchedEmbedder]:
    """Chia đoạn kèm kiểm trước (preflight). Vượt giới hạn thì từ chối CẢ file (422), không bao giờ cắt bớt.

    Thứ tự: (1) số ký tự, trước mọi việc khác; (2) "semantic" (embed ngay lúc cắt): từ chối nếu cận dưới số đoạn
    đã vượt giới hạn, trước khi embed; (3) số đoạn thật, trước khi embed đoạn (và trước khi trích đồ thị).
    Riêng "semantic" sát ngưỡng vẫn có thể tốn phí embedding lúc cắt rồi mới bị từ chối ở (3); phí đó bị chặn
    trên bởi giới hạn ký tự.
    """
    if max_chunks is None:
        max_chunks = _int_setting("MAX_CHUNKS", 1000)
    # Mặc định = 200 đoạn x 8.000 ký tự: file lớn nhất mà giới hạn 200 đoạn trước đây còn nhận được.
    max_chars = _int_setting("MAX_TEXT_CHARS", 1_600_000)
    characters = len(normalize(text))
    if characters > max_chars:
        raise HTTPException(
            status_code=422, detail=f"File has {characters} characters of text, limit is {max_chars}"
        )
    if method == "semantic":
        expected = min_semantic_chunks(text, params)
        if expected > max_chunks:
            raise HTTPException(
                status_code=422, detail=f"File produces at least {expected} chunks, {label} is {max_chunks}"
            )
    embedder = _BatchedEmbedder()
    try:
        chunks = chunk(text, method, params, embed_fn=embedder)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not chunks:
        # Thường là PDF scan (ảnh), không có lớp chữ. Không làm OCR.
        raise HTTPException(status_code=422, detail="No extractable text in file")
    if len(chunks) > max_chunks:
        raise HTTPException(
            status_code=422, detail=f"File produces {len(chunks)} chunks, {label} is {max_chunks}"
        )
    return chunks, embedder


def _chunk_prefixes(filename: str | None, text: str, chunks: list[Chunk]) -> list[str | None]:
    """K2b: tiền tố metadata từng đoạn (tên tài liệu + heading_path của chunker structure). Chunker khác không có
    heading_path -> tiền tố chỉ còn tên tài liệu. Luôn trả về (không tốn phí) để backend lưu cho BM25."""
    title = document_title(filename, normalize(text))
    return [chunk_prefix(title, c.metadata.get("heading_path")) for c in chunks]


@app.post("/embed")
def embed_query(
    payload: dict = Body(...),
    x_internal_token: str | None = Header(default=None),
) -> dict:
    """TASK-57b: embedding MỘT câu hỏi chat để truy hồi kb_chunks. Chỉ backend gọi."""
    _require_internal_token(x_internal_token)
    text = payload.get("text")
    if not isinstance(text, str) or not text.strip():
        raise HTTPException(status_code=422, detail="Field 'text' must be a non-empty string")
    # Chỉ cần đủ ý để so khớp; cắt bớt để câu rất dài không tốn thêm token embedding.
    text = " ".join(text.split())[: _int_setting("MAX_QUERY_CHARS", 2000)]
    model, vectors, prompt_tokens = _embed([text])
    return {"model": model, "prompt_tokens": prompt_tokens, "embedding": vectors[0]}


@app.post("/analyze-query")
def analyze_query(
    payload: dict = Body(...),
    x_internal_token: str | None = Header(default=None),
) -> dict:
    """TASK-80: viết lại câu hỏi chat thành truy vấn tìm kiếm (bước analyze_query của pipeline RAG).
    Chỉ backend gọi. Token chỉ được trả về để backend ghi log chi phí, không trừ credit người dùng."""
    _require_internal_token(x_internal_token)
    text = payload.get("text")
    if not isinstance(text, str) or not text.strip():
        raise HTTPException(status_code=422, detail="Field 'text' must be a non-empty string")
    # K1: lịch sử không bắt buộc; có thì phải là danh sách {role, content}.
    history = _messages_field(payload, "history", required=False)
    try:
        return rewrite_query(
            text,
            history=history,
            base_url=_setting("LITELLM_BASE_URL", "http://127.0.0.1:4000/v1"),
            api_key=_setting("LITELLM_MASTER_KEY", "sk-1234"),
            model=_setting("ANALYZE_QUERY_MODEL", "gpt-4o-mini"),
        )
    except QueryAnalysisError as exc:
        logger.warning("Query analysis failed: %s", exc)
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/suggest-questions")
def suggest(
    payload: dict = Body(...),
    x_internal_token: str | None = Header(default=None),
) -> dict:
    """H5: 2 câu hỏi gợi ý sau câu từ chối. Chỉ backend gọi; token chỉ để ghi log chi phí."""
    _require_internal_token(x_internal_token)
    question = payload.get("question")
    excerpts = payload.get("excerpts")
    if not isinstance(question, str) or not question.strip():
        raise HTTPException(status_code=422, detail="Field 'question' must be a non-empty string")
    if not isinstance(excerpts, list) or not excerpts or not all(isinstance(e, str) for e in excerpts):
        raise HTTPException(status_code=422, detail="Field 'excerpts' must be a non-empty list of strings")
    try:
        return suggest_questions(
            question,
            excerpts,
            base_url=_setting("LITELLM_BASE_URL", "http://127.0.0.1:4000/v1"),
            api_key=_setting("LITELLM_MASTER_KEY", "sk-1234"),
            model=_setting("SUGGEST_MODEL", "gpt-4o-mini"),
        )
    except SuggestionError as exc:
        logger.warning("Question suggestion failed: %s", exc)
        raise HTTPException(status_code=502, detail=str(exc)) from exc


def _messages_field(payload: dict, name: str, *, required: bool) -> list[dict] | None:
    """Trường danh sách tin nhắn [{role: str, content: str}]. Sai kiểu -> 422."""
    value = payload.get(name)
    if value is None and not required:
        return None
    if not isinstance(value, list) or (required and not value):
        raise HTTPException(status_code=422, detail=f"Field '{name}' must be a non-empty list of messages")
    for item in value:
        if not isinstance(item, dict) or not isinstance(item.get("role"), str) \
                or not isinstance(item.get("content"), str):
            raise HTTPException(status_code=422, detail=f"Each item of '{name}' needs string 'role' and 'content'")
    return value


@app.post("/summarize")
def summarize_conversation(
    payload: dict = Body(...),
    x_internal_token: str | None = Header(default=None),
) -> dict:
    """K1: tóm tắt cuốn chiếu phần hội thoại đã rời cửa sổ gần nhất. Body: {previous_summary?, messages: [...]}.
    Chỉ backend gọi; token trả về để ghi log, không trừ credit."""
    _require_internal_token(x_internal_token)
    messages = _messages_field(payload, "messages", required=True)
    previous = payload.get("previous_summary")
    if previous is not None and not isinstance(previous, str):
        raise HTTPException(status_code=422, detail="Field 'previous_summary' must be a string")
    try:
        return summarize(
            previous,
            messages,
            base_url=_setting("LITELLM_BASE_URL", "http://127.0.0.1:4000/v1"),
            api_key=_setting("LITELLM_MASTER_KEY", "sk-1234"),
            model=_setting("MEMORY_MODEL", "gpt-4o-mini"),
        )
    except MemoryLLMError as exc:
        logger.warning("Summarize failed: %s", exc)
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/memory/extract")
def memory_extract(
    payload: dict = Body(...),
    x_internal_token: str | None = Header(default=None),
) -> dict:
    """K2: rút thông tin bền về người dùng từ lượt hỏi đáp vừa xong, rồi embedding từng mục (để backend gộp mục
    trùng theo cosine và truy hồi theo câu hỏi). Body: {messages: [...], known?: [str]}.
    Trả {memories: [{content, embedding}], model, prompt_tokens, completion_tokens, embedding_model,
    embedding_tokens}. Chỉ backend gọi; token chỉ ghi log, không trừ credit."""
    _require_internal_token(x_internal_token)
    messages = _messages_field(payload, "messages", required=True)
    known = payload.get("known")
    if known is not None and (not isinstance(known, list) or not all(isinstance(k, str) for k in known)):
        raise HTTPException(status_code=422, detail="Field 'known' must be a list of strings")
    try:
        result = extract_memories(
            messages,
            known,
            base_url=_setting("LITELLM_BASE_URL", "http://127.0.0.1:4000/v1"),
            api_key=_setting("LITELLM_MASTER_KEY", "sk-1234"),
            model=_setting("MEMORY_MODEL", "gpt-4o-mini"),
        )
    except MemoryLLMError as exc:
        logger.warning("Memory extraction failed: %s", exc)
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    contents = result["memories"]
    embedding_model, vectors, embedding_tokens = (None, [], 0)
    if contents:
        embedding_model, vectors, embedding_tokens = _embed(contents)
    return {
        "memories": [{"content": c, "embedding": v} for c, v in zip(contents, vectors)],
        "model": result["model"],
        "prompt_tokens": result["prompt_tokens"],
        "completion_tokens": result["completion_tokens"],
        "embedding_model": embedding_model,
        "embedding_tokens": embedding_tokens,
    }


_graph_store_cache: GraphStore | None = None


def _graph_store() -> GraphStore:
    """Kết nối Neo4j một lần (lazy: ai-service vẫn chạy khi không có Neo4j, chỉ /graph/* báo 503)."""
    global _graph_store_cache
    if _graph_store_cache is None:
        from neo4j import GraphDatabase

        driver = GraphDatabase.driver(
            _setting("NEO4J_URI", "bolt://localhost:7687"),
            auth=(_setting("NEO4J_USER", "neo4j"), _setting("NEO4J_PASSWORD", "conduit-dev-neo4j")),
        )
        store = GraphStore(driver)
        store.ensure_schema()
        _graph_store_cache = store
    return _graph_store_cache


def _store_or_503() -> GraphStore:
    try:
        return _graph_store()
    except Exception as exc:  # noqa: BLE001 - mọi lỗi kết nối/xác thực Neo4j
        logger.warning("Neo4j unavailable: %s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Graph database unavailable") from exc


def _require_id(value: str, name: str) -> str:
    if not value or len(value) > 64 or not all(ch.isalnum() or ch == "-" for ch in value):
        raise HTTPException(status_code=422, detail=f"Field '{name}' must be a UUID-like id")
    return value


@app.post("/graph/ingest")
def graph_ingest(
    file: UploadFile = File(...),
    agent_id: str = Form(...),
    knowledge_base_id: str = Form(...),
    method: str = Form(DEFAULT_METHOD),
    params: str = Form("{}"),
    x_internal_token: str | None = Header(default=None),
) -> dict:
    """TASK-78: đọc file -> chia đoạn (chunker chung) -> mỗi đoạn trích thực thể/quan hệ bằng LLM ->
    ghi Neo4j. Tốn phí 1 lượt gpt-4o-mini cho mỗi đoạn; token trả về để backend ghi log chi phí."""
    _require_internal_token(x_internal_token)
    agent_id = _require_id(agent_id, "agent_id")
    knowledge_base_id = _require_id(knowledge_base_id, "knowledge_base_id")
    text = _read_document(file)
    method_used = _resolve_method(text, method, params)
    parsed = _parse_params(method_used, params)
    max_chunks = min(_int_setting("MAX_GRAPH_CHUNKS", 100), _int_setting("MAX_CHUNKS", 1000))
    chunks, embedder = _chunk_document(text, method_used, parsed, max_chunks, "graph limit")
    store = _store_or_503()
    model = _setting("GRAPH_EXTRACT_MODEL", "gpt-4o-mini")
    totals = {"entities": 0, "relations": 0, "prompt_tokens": 0, "completion_tokens": 0, "failed_chunks": 0}
    try:
        for c in chunks:
            try:
                graph = extract_graph(
                    c.text,
                    base_url=_setting("LITELLM_BASE_URL", "http://127.0.0.1:4000/v1"),
                    api_key=_setting("LITELLM_MASTER_KEY", "sk-1234"),
                    model=model,
                    max_tokens=_int_setting("GRAPH_EXTRACT_MAX_TOKENS", EXTRACT_MAX_TOKENS_DEFAULT),
                )
            except GraphError as exc:
                # Đoạn lỗi vẫn được lưu (không có thực thể): truy hồi qua đoạn lân cận vẫn dùng được.
                logger.warning("Graph extraction failed for chunk %d: %s", c.index, exc)
                graph = {"entities": [], "relations": [], "prompt_tokens": 0, "completion_tokens": 0}
                totals["failed_chunks"] += 1
            store.ingest_chunk(agent_id=agent_id, kb_id=knowledge_base_id, source=file.filename or "",
                               index=c.index, text=c.text, graph=graph)
            totals["entities"] += len(graph["entities"])
            totals["relations"] += len(graph["relations"])
            totals["prompt_tokens"] += graph.get("prompt_tokens") or 0
            totals["completion_tokens"] += graph.get("completion_tokens") or 0
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001 - lỗi ghi Neo4j giữa chừng: dọn phần đã ghi
        logger.warning("Graph ingest failed: %s", type(exc).__name__)
        try:
            store.delete_kb(agent_id=agent_id, kb_id=knowledge_base_id)
        except Exception:  # noqa: BLE001
            logger.error("Could not clean up partial graph for kb=%s", knowledge_base_id)
        raise HTTPException(status_code=502, detail="Graph ingest failed") from exc
    if totals["failed_chunks"] == len(chunks):
        store.delete_kb(agent_id=agent_id, kb_id=knowledge_base_id)
        raise HTTPException(status_code=502, detail="Entity extraction failed for every chunk")
    logger.info("Graph ingested file=%s agent=%s chunks=%d %s", file.filename, agent_id, len(chunks), totals)
    return {"source": file.filename, "method": method, "method_used": method_used, "model": model, "chunks": len(chunks),
            "chunking_prompt_tokens": embedder.prompt_tokens, **totals}


@app.post("/graph/delete")
def graph_delete(
    payload: dict = Body(...),
    x_internal_token: str | None = Header(default=None),
) -> dict:
    """Hybrid: xóa phần đồ thị của MỘT file (khi ghi kb_chunks thất bại sau khi đã nạp đồ thị). Chỉ trong phạm vi agent."""
    _require_internal_token(x_internal_token)
    agent_id = _require_id(str(payload.get("agent_id") or ""), "agent_id")
    kb_id = _require_id(str(payload.get("knowledge_base_id") or ""), "knowledge_base_id")
    store = _store_or_503()
    try:
        store.delete_kb(agent_id=agent_id, kb_id=kb_id)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Graph delete failed: %s", type(exc).__name__)
        raise HTTPException(status_code=502, detail="Graph delete failed") from exc
    return {"deleted": True}


@app.post("/graph/query")
def graph_query(
    payload: dict = Body(...),
    x_internal_token: str | None = Header(default=None),
) -> dict:
    """TASK-78: truy hồi từ đồ thị cho MỘT agent. Không gọi LLM. Trả cùng dạng với truy hồi vector."""
    _require_internal_token(x_internal_token)
    agent_id = _require_id(str(payload.get("agent_id") or ""), "agent_id")
    question = payload.get("question")
    if not isinstance(question, str) or not question.strip():
        raise HTTPException(status_code=422, detail="Field 'question' must be a non-empty string")
    top_k = payload.get("top_k", 5)
    if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= 20:
        raise HTTPException(status_code=422, detail="Field 'top_k' must be an integer between 1 and 20")
    ranking = payload.get("ranking", "v2")
    if ranking not in ("v1", "v2"):
        raise HTTPException(status_code=422, detail="Field 'ranking' must be 'v1' or 'v2'")
    question = " ".join(question.split())[: _int_setting("MAX_QUERY_CHARS", 2000)]
    store = _store_or_503()
    try:
        chunks = store.query(agent_id=agent_id, question=question, top_k=top_k, ranking=ranking)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Graph query failed: %s", type(exc).__name__)
        raise HTTPException(status_code=502, detail="Graph query failed") from exc
    return {"chunks": chunks}


@app.post("/chunk")
def chunk_only(
    file: UploadFile = File(...),
    method: str = Form(DEFAULT_METHOD),
    params: str = Form("{}"),
    x_internal_token: str | None = Header(default=None),
) -> dict:
    """TASK-75: đọc file -> chia đoạn theo `method`/`params`, KHÔNG embedding đoạn.

    Dùng cho đường graph (TASK-78 gọi chunker chung) và xem trước cách cắt. Riêng "semantic" vẫn
    tốn phí embedding câu để tìm chỗ đổi chủ đề (`chunking_prompt_tokens`).
    """
    _require_internal_token(x_internal_token)
    text = _read_document(file)
    method_used = _resolve_method(text, method, params)
    parsed = _parse_params(method_used, params)
    chunks, embedder = _chunk_document(text, method_used, parsed)
    prefixes = _chunk_prefixes(file.filename, text, chunks)
    logger.info("Chunked file=%s method=%s method_used=%s chunks=%d", file.filename, method, method_used, len(chunks))
    return {
        "source": file.filename,
        "method": method,
        "method_used": method_used,
        "params": parsed,
        "chunking_prompt_tokens": embedder.prompt_tokens,
        "chunks": [{**c.to_dict(), "context": p} for c, p in zip(chunks, prefixes)],
    }


@app.post("/chunk-embed")
def chunk_embed(
    file: UploadFile = File(...),
    method: str = Form(DEFAULT_METHOD),
    params: str = Form("{}"),
    metadata_prefix: bool = Form(False),
    x_internal_token: str | None = Header(default=None),
) -> dict:
    """Đọc file -> chia đoạn (TASK-75: theo `method`/`params`) -> embedding. Chỉ backend gọi.

    K2b: mỗi đoạn có `context` (tên tài liệu + các cấp tiêu đề, xem chunk_context.py). `metadata_prefix` = true thì
    embedding chuỗi "context + dòng trống + text"; `text` trả về vẫn là nội dung gốc.

    `method` = "auto" (K4): ai-service tự chọn structure/fixed theo tiêu đề của văn bản, trả về ở `method_used`.
    Không gửi `method` thì giữ hành vi cũ: cắt cố định CHUNK_SIZE/CHUNK_OVERLAP (mặc định 1000/0, theo kết quả TASK-76).
    Trường cũ (`index`, `text`, `embedding`) giữ nguyên tên; các trường mới chỉ thêm vào.
    """
    _require_internal_token(x_internal_token)
    text = _read_document(file)
    method_used = _resolve_method(text, method, params)
    parsed = _parse_params(method_used, params)
    chunks, embedder = _chunk_document(text, method_used, parsed)

    prefixes = _chunk_prefixes(file.filename, text, chunks)
    inputs = [index_text(p, c.text) if metadata_prefix else c.text for c, p in zip(chunks, prefixes)]
    model, vectors, prompt_tokens, calls = _embed_batched(inputs)

    logger.info(
        "Embedded file=%s method=%s method_used=%s metadata_prefix=%s chunks=%d requests=%d model=%s"
        " prompt_tokens=%s chunking_prompt_tokens=%s",
        file.filename, method, method_used, metadata_prefix, len(chunks), calls, model, prompt_tokens,
        embedder.prompt_tokens,
    )
    return {
        "model": model,
        "prompt_tokens": prompt_tokens,
        "chunking_prompt_tokens": embedder.prompt_tokens,
        "source": file.filename,
        "method": method,
        "method_used": method_used,
        "params": parsed,
        "metadata_prefix": metadata_prefix,
        "chunks": [
            {**c.to_dict(), "context": p, "embedding": vector} for c, p, vector in zip(chunks, prefixes, vectors)
        ],
    }
