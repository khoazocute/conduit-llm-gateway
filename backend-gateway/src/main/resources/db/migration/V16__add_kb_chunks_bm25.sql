-- K2a (docs/tasks/2026-12-21/tasks.md): truy hoi lai vector + BM25 qua RRF.
--
-- Day la BM25 Okapi THAT (k1 = 1,2, b = 0,75, IDF = ln(1 + (N - df + 0,5) / (df + 0,5))), KHONG phai ts_rank:
-- ts_rank/ts_rank_cd cua PostgreSQL khong co IDF. Cong thuc tinh trong KnowledgeBaseRepository.findBm25Chunks, N, df va
-- do dai trung binh tinh tren kho cua MOT agent (tai lieu ready, conversation_id IS NULL), dung nhu
-- experiments/rag/eval_retrieval_combo.py.
--
-- Tach tu = \w+ cua script offline: chuan hoa NFC, chu thuong, moi chuoi chu/so/gach duoi lien nhau la mot tu (khong
-- stemming, khong bo stop word). KHONG dung parser cua to_tsvector: parser tach tai dau gach duoi ("x_a", "__start__" o
-- Qasper) va khong chuan hoa NFC (cau hoi MLQA co dau tach roi). tsvector dung tu cac tu kem vi tri (1, 2, ...) de dem tf.
-- Cau hoi tach bang CUNG ham nen tu cua cau hoi va cua doan luon khop nhau.
-- Doi chieu voi Python tren kho K1: experiments/rag/check_bm25_sql.py.
CREATE FUNCTION conduit_lexical_terms(t text) RETURNS tsvector
    LANGUAGE sql IMMUTABLE PARALLEL SAFE
    AS $$ SELECT coalesce(string_agg(quote_literal(x.m[1]) || ':' || least(x.n, 16383), ' '), '')::tsvector
          FROM regexp_matches(lower(normalize(coalesce(t, ''), NFC)), '[[:alnum:]_]+', 'g') WITH ORDINALITY AS x(m, n) $$;

-- So tu cua doan (do dai dl trong BM25) = tong so vi tri cua moi tu. Doan toi da 4.000 ky tu nen khong cham gioi han
-- vi tri cua tsvector (16.383) hay 256 vi tri moi tu.
CREATE FUNCTION conduit_token_count(v tsvector) RETURNS integer
    LANGUAGE sql IMMUTABLE PARALLEL SAFE
    AS $$ SELECT coalesce(sum(cardinality(positions)), 0)::int FROM unnest(v) $$;

-- Cot sinh tu chunk_text: doan cu duoc tinh luon, luong nap tai lieu khong phai doi. Khong them GIN: BM25 can thong ke
-- tren toan kho cua agent nen truy van quet theo agent_id, khong loc bang @@.
ALTER TABLE kb_chunks
    ADD COLUMN lexical_tsv tsvector GENERATED ALWAYS AS (conduit_lexical_terms(chunk_text)) STORED,
    ADD COLUMN lexical_len integer GENERATED ALWAYS AS (conduit_token_count(conduit_lexical_terms(chunk_text))) STORED;
