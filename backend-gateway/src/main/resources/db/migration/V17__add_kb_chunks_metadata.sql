-- K2b (docs/tasks/2026-12-21/tasks.md): metadata cua doan, luu RIENG voi chunk_text goc.
--   context_prefix : ten tai lieu + cac cap tieu de do ai-service tao (chunk_context.py), vd.
--                    "Luat Dat dai > Chuong II > Dieu 12. ...". Khong goi LLM. Luon luu (ke ca khi embedding khong
--                    dung tien to) de BM25 co the tim tren tien to ma khong phai lap chi muc lai.
--   chunk_metadata : metadata ai-service tra ve (heading, heading_path).
--   start_char, end_char : vi tri doan trong van ban da chuan hoa, de trich dan.
-- Doan nap truoc V17: cac cot nay NULL; lexical_ctx_* khi do bang lexical_* (khong co tien to).
ALTER TABLE kb_chunks
    ADD COLUMN context_prefix text,
    ADD COLUMN chunk_metadata jsonb,
    ADD COLUMN start_char integer,
    ADD COLUMN end_char integer;

-- BM25 tren "tien to + dong moi + noi dung" (retrieve.params.bm25_metadata). Cung ham tach tu voi lexical_tsv (V16).
ALTER TABLE kb_chunks
    ADD COLUMN lexical_ctx_tsv tsvector GENERATED ALWAYS AS (
        conduit_lexical_terms(coalesce(context_prefix || E'\n', '') || chunk_text)) STORED,
    ADD COLUMN lexical_ctx_len integer GENERATED ALWAYS AS (
        conduit_token_count(conduit_lexical_terms(coalesce(context_prefix || E'\n', '') || chunk_text))) STORED;
