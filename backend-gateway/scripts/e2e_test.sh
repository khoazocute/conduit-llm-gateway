#!/bin/bash
# E2E test script for Auth + Agent vertical (backend-gateway)
# Runs the full checklist from CLAUDE.md section 8.7 against a live backend.
# Requires: backend running at localhost:8081/api, docker-compose stack up (Postgres reachable via `docker exec conduit-postgres psql`).

BASE="http://localhost:8081/api"
PASS=0
FAIL=0
RESULTS=()

# Unique emails per run so re-running the script doesn't collide with previous data.
RUN_ID=$(date +%s)
USER_EMAIL="e2e.user.${RUN_ID}@conduit.dev"
ADMIN_EMAIL="e2e.admin.${RUN_ID}@conduit.dev"
OTHER_EMAIL="e2e.other.${RUN_ID}@conduit.dev"
PASSWORD="password123"
# Lenh psql de nang role (2 cho). Mac dinh qua docker-compose local; CI dat PSQL tro thang
# vao service Postgres (khong co container conduit-postgres), vd:
#   PSQL="psql postgresql://conduit:conduit@localhost:5432/conduit"
PSQL="${PSQL:-docker exec conduit-postgres psql -U conduit -d conduit}"
# D8: chuoi bi mat lam instructions cua agent; test kiem no KHONG lot ra cho nguoi mua/an danh.
INSTR_SECRET="e2e-secret-instructions-${RUN_ID}"

COOKIE_JAR=$(mktemp)

json_get() {
  # $1 = json string, $2 = key (top-level, simple string/number field)
  echo "$1" | grep -o "\"$2\":\"[^\"]*\"" | head -1 | cut -d'"' -f4
}

json_get_nested_id() {
  # extracts the FIRST "id":"..." occurrence (used for user.id in AuthResponse)
  echo "$1" | grep -o '"id":"[^"]*"' | head -1 | cut -d'"' -f4
}

check() {
  local name="$1" expected="$2" actual="$3" body="$4"
  if [ "$expected" == "$actual" ]; then
    PASS=$((PASS+1))
    RESULTS+=("PASS | $name | expected=$expected actual=$actual")
  else
    FAIL=$((FAIL+1))
    RESULTS+=("FAIL | $name | expected=$expected actual=$actual | body=$body")
  fi
}

http() {
  # $1=method $2=url $3=data(optional) $4=extra_curl_args(optional, e.g. -H "Authorization: Bearer x")
  local method="$1" url="$2" data="$3"
  shift 3
  if [ -n "$data" ]; then
    curl -s -w "\n%{http_code}" -X "$method" "$url" -H "Content-Type: application/json" -d "$data" "$@"
  else
    curl -s -w "\n%{http_code}" -X "$method" "$url" "$@"
  fi
}

split_body_code() {
  # sets globals BODY and CODE from a curl -w "\n%{http_code}" response
  BODY=$(echo "$1" | sed '$d')
  CODE=$(echo "$1" | tail -n1)
}

echo "==================================================================="
echo " E2E test run: $RUN_ID"
echo "==================================================================="

# --- 1. Register user ---
RESP=$(curl -s -w "\n%{http_code}" -c "$COOKIE_JAR" -X POST "$BASE/auth/register" \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"$USER_EMAIL\",\"password\":\"$PASSWORD\",\"full_name\":\"E2E User\"}")
split_body_code "$RESP"
check "register user -> 201" "201" "$CODE" "$BODY"
USER_ID=$(json_get_nested_id "$BODY")
USER_ACCESS=$(json_get "$BODY" "access_token")
[ -n "$(echo "$BODY" | grep -o '"created_at":"[^"]*"')" ] && check "register: created_at populated (not null)" "true" "true" "" || check "register: created_at populated (not null)" "true" "false" "$BODY"
echo "$BODY" | grep -q '"refresh_token"' && check "register: no refresh_token leaked in JSON body" "absent" "present" "$BODY" || check "register: no refresh_token leaked in JSON body" "absent" "absent" ""

echo "$BODY" | grep -q '"role":"user"' && check "register without role -> default role=user" "true" "true" "" || check "register without role -> default role=user" "true" "false" "$BODY"

# --- 1b. D8 (2026-10-22): choose role at sign-up ---
# Buoc 9 ben duoi van nang role bang SQL vi cac buoc sau dung chinh tai khoan do, va
# script thi nghiem (run_experiment.py, e2e_workflow_test.sh) van dung duong SQL.
RESP=$(curl -s -w "\n%{http_code}" -X POST "$BASE/auth/register" \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"e2e.selfcreator.${RUN_ID}@conduit.dev\",\"password\":\"$PASSWORD\",\"full_name\":\"Self Creator\",\"role\":\"creator\"}")
split_body_code "$RESP"
check "register with role=creator -> 201" "201" "$CODE" "$BODY"
echo "$BODY" | grep -q '"role":"creator"' && check "register with role=creator -> role=creator" "true" "true" "" || check "register with role=creator -> role=creator" "true" "false" "$BODY"
SELF_CREATOR_ACCESS=$(json_get "$BODY" "access_token")
RESP=$(curl -s -w "\n%{http_code}" -X POST "$BASE/agents" \
  -H "Authorization: Bearer $SELF_CREATOR_ACCESS" -H "Content-Type: application/json" \
  -d '{"title":"Self-signup Creator Agent","price_vnd":1000,"default_credit_granted":10}')
split_body_code "$RESP"
check "self-registered creator can POST /agents -> 201" "201" "$CODE" "$BODY"
# Chu agent CHUA dat instructions van phai nhan truong (""), de frontend phan biet voi ban cong
# khai (khong co truong) va khong ghi de mat system prompt khi luu.
echo "$BODY" | grep -q '"instructions":""' && check "D8: owner view always carries instructions field (empty when unset)" "true" "true" "" || check "D8: owner view always carries instructions field (empty when unset)" "true" "false" "$BODY"

RESP=$(curl -s -w "\n%{http_code}" -X POST "$BASE/auth/register" \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"e2e.selfadmin.${RUN_ID}@conduit.dev\",\"password\":\"$PASSWORD\",\"full_name\":\"Self Admin\",\"role\":\"admin\"}")
split_body_code "$RESP"
check "register with role=admin -> 400 (admin not self-selectable)" "400" "$CODE" "$BODY"
echo "$BODY" | grep -q '"role"' && check "role=admin rejection names the role field" "true" "true" "" || check "role=admin rejection names the role field" "true" "false" "$BODY"

RESP=$(curl -s -w "\n%{http_code}" -X POST "$BASE/auth/register" \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"e2e.badrole.${RUN_ID}@conduit.dev\",\"password\":\"$PASSWORD\",\"full_name\":\"Bad Role\",\"role\":\"superuser\"}")
split_body_code "$RESP"
check "register with unknown role -> 400" "400" "$CODE" "$BODY"

# --- 2. Duplicate register -> 409 ---
RESP=$(curl -s -w "\n%{http_code}" -X POST "$BASE/auth/register" \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"$USER_EMAIL\",\"password\":\"$PASSWORD\",\"full_name\":\"Dup\"}")
split_body_code "$RESP"
check "duplicate email register -> 409" "409" "$CODE" "$BODY"

# --- 3. Validation error -> 400 ---
RESP=$(curl -s -w "\n%{http_code}" -X POST "$BASE/auth/register" \
  -H "Content-Type: application/json" \
  -d '{"email":"bad-email","password":"123","full_name":""}')
split_body_code "$RESP"
check "invalid register payload -> 400" "400" "$CODE" "$BODY"
echo "$BODY" | grep -q '"full_name"' && check "validation details use snake_case field names" "true" "true" "" || check "validation details use snake_case field names" "true" "false" "$BODY"

# --- 4. Login ---
RESP=$(curl -s -w "\n%{http_code}" -c "$COOKIE_JAR" -X POST "$BASE/auth/login" \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"$USER_EMAIL\",\"password\":\"$PASSWORD\"}")
split_body_code "$RESP"
check "login -> 200" "200" "$CODE" "$BODY"
USER_ACCESS=$(json_get "$BODY" "access_token")

# --- 5. Login with wrong password -> 401 ---
RESP=$(curl -s -w "\n%{http_code}" -X POST "$BASE/auth/login" \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"$USER_EMAIL\",\"password\":\"wrongpassword\"}")
split_body_code "$RESP"
check "login wrong password -> 401" "401" "$CODE" "$BODY"

# --- 6. GET /users/me ---
RESP=$(curl -s -w "\n%{http_code}" "$BASE/users/me" -H "Authorization: Bearer $USER_ACCESS")
split_body_code "$RESP"
check "GET /users/me with token -> 200" "200" "$CODE" "$BODY"

# --- 7. GET /users/me without token -> 401 ---
RESP=$(curl -s -w "\n%{http_code}" "$BASE/users/me")
split_body_code "$RESP"
check "GET /users/me without token -> 401" "401" "$CODE" "$BODY"

# --- 8. POST /agents as role=user -> 403 ---
RESP=$(curl -s -w "\n%{http_code}" -X POST "$BASE/agents" \
  -H "Authorization: Bearer $USER_ACCESS" -H "Content-Type: application/json" \
  -d '{"title":"Blocked Agent","price_vnd":1000,"default_credit_granted":10}')
split_body_code "$RESP"
check "POST /agents as role=user -> 403" "403" "$CODE" "$BODY"

# --- 9. Promote to creator via SQL, re-login ---
$PSQL -c "UPDATE users SET role='creator' WHERE id='$USER_ID';" > /dev/null
RESP=$(curl -s -w "\n%{http_code}" -X POST "$BASE/auth/login" \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"$USER_EMAIL\",\"password\":\"$PASSWORD\"}")
split_body_code "$RESP"
CREATOR_ACCESS=$(json_get "$BODY" "access_token")
echo "$BODY" | grep -q '"role":"creator"' && check "re-login reflects promoted role=creator" "true" "true" "" || check "re-login reflects promoted role=creator" "true" "false" "$BODY"

# --- 10. Create agent as creator -> 201, draft ---
RESP=$(curl -s -w "\n%{http_code}" -X POST "$BASE/agents" \
  -H "Authorization: Bearer $CREATOR_ACCESS" -H "Content-Type: application/json" \
  -d "{\"title\":\"E2E Agent $RUN_ID\",\"introduction\":\"An automated test agent\",\"instructions\":\"$INSTR_SECRET\",\"price_vnd\":1000,\"default_credit_granted\":10}")
split_body_code "$RESP"
check "POST /agents as creator -> 201" "201" "$CODE" "$BODY"
AGENT_ID=$(json_get_nested_id "$BODY")
echo "$BODY" | grep -q "$INSTR_SECRET" && check "D8: owner sees own instructions on create" "true" "true" "" || check "D8: owner sees own instructions on create" "true" "false" "$BODY"
echo "$BODY" | grep -q '"status":"draft"' && check "new agent status = draft" "true" "true" "" || check "new agent status = draft" "true" "false" "$BODY"
echo "$BODY" | grep -q '"created_at":null' && check "agent created_at populated (not null)" "true" "false" "$BODY" || check "agent created_at populated (not null)" "true" "true" ""

# --- 11. GET /agents/mine?status=draft ---
RESP=$(curl -s -w "\n%{http_code}" "$BASE/agents/mine?status=draft" -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
check "GET /agents/mine?status=draft -> 200" "200" "$CODE" "$BODY"
echo "$BODY" | grep -q "$AGENT_ID" && check "agents/mine includes newly created agent" "true" "true" "" || check "agents/mine includes newly created agent" "true" "false" "$BODY"

# --- 12. Submit agent -> pending ---
RESP=$(curl -s -w "\n%{http_code}" -X POST "$BASE/agents/$AGENT_ID/submit" -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
check "POST /agents/{id}/submit -> 200" "200" "$CODE" "$BODY"
echo "$BODY" | grep -q '"status":"pending"' && check "agent status after submit = pending" "true" "true" "" || check "agent status after submit = pending" "true" "false" "$BODY"

# --- 13. Submit again (wrong status) -> 409 ---
RESP=$(curl -s -w "\n%{http_code}" -X POST "$BASE/agents/$AGENT_ID/submit" -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
check "double-submit (pending->pending) -> 409" "409" "$CODE" "$BODY"

# --- 14. Register admin, promote, login ---
RESP=$(curl -s -w "\n%{http_code}" -X POST "$BASE/auth/register" \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"$ADMIN_EMAIL\",\"password\":\"$PASSWORD\",\"full_name\":\"E2E Admin\"}")
split_body_code "$RESP"
ADMIN_ID=$(json_get_nested_id "$BODY")
$PSQL -c "UPDATE users SET role='admin' WHERE id='$ADMIN_ID';" > /dev/null
RESP=$(curl -s -w "\n%{http_code}" -X POST "$BASE/auth/login" \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"$ADMIN_EMAIL\",\"password\":\"$PASSWORD\"}")
split_body_code "$RESP"
ADMIN_ACCESS=$(json_get "$BODY" "access_token")

# --- 15. Non-admin cannot list pending -> 403 ---
RESP=$(curl -s -w "\n%{http_code}" "$BASE/admin/agents/pending" -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
check "non-admin GET /admin/agents/pending -> 403" "403" "$CODE" "$BODY"

# --- 16. Admin lists pending, sees our agent ---
RESP=$(curl -s -w "\n%{http_code}" "$BASE/admin/agents/pending" -H "Authorization: Bearer $ADMIN_ACCESS")
split_body_code "$RESP"
check "admin GET /admin/agents/pending -> 200" "200" "$CODE" "$BODY"
echo "$BODY" | grep -q "$AGENT_ID" && check "pending list includes our agent" "true" "true" "" || check "pending list includes our agent" "true" "false" "$BODY"
echo "$BODY" | grep -q "$INSTR_SECRET" && check "D8: admin sees instructions in pending list (to review them)" "true" "true" "" || check "D8: admin sees instructions in pending list (to review them)" "true" "false" "$BODY"

# --- 17. Admin approves ---
RESP=$(curl -s -w "\n%{http_code}" -X POST "$BASE/admin/agents/$AGENT_ID/approve" -H "Authorization: Bearer $ADMIN_ACCESS")
split_body_code "$RESP"
check "admin approve -> 200" "200" "$CODE" "$BODY"
echo "$BODY" | grep -q '"status":"published"' && check "agent status after approve = published" "true" "true" "" || check "agent status after approve = published" "true" "false" "$BODY"

# --- 18. Public listing shows published agent (no auth) ---
# Loc theo tieu de duy nhat cua lan chay nay (q): danh sach khong sap xep, 20 dong/trang, nen DB da co nhieu agent
# published tu cac lan chay truoc thi agent moi co the nam ngoai trang dau.
RESP=$(curl -s -w "\n%{http_code}" "$BASE/agents?q=E2E%20Agent%20$RUN_ID")
split_body_code "$RESP"
check "GET /agents (public, no auth) -> 200" "200" "$CODE" "$BODY"
echo "$BODY" | grep -q "$AGENT_ID" && check "public listing includes published agent" "true" "true" "" || check "public listing includes published agent" "true" "false" "$BODY"

# --- 18b. D8: instructions must NEVER reach buyers, other creators or anonymous visitors ---
# GET /agents va GET /agents/{id} la permitAll va dung chung AgentResponse -> day la cho de lo nhat.
echo "$BODY" | grep -q "$INSTR_SECRET" && check "D8: public listing hides instructions" "absent" "present" "$BODY" || check "D8: public listing hides instructions" "absent" "absent" ""

RESP=$(curl -s -w "\n%{http_code}" "$BASE/agents/$AGENT_ID")
split_body_code "$RESP"
check "D8: anonymous GET /agents/{id} -> 200" "200" "$CODE" "$BODY"
echo "$BODY" | grep -q '"instructions"' && check "D8: anonymous GET /agents/{id} has no instructions field" "absent" "present" "$BODY" || check "D8: anonymous GET /agents/{id} has no instructions field" "absent" "absent" ""

RESP=$(curl -s -w "\n%{http_code}" -X POST "$BASE/auth/register" \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"e2e.buyer.${RUN_ID}@conduit.dev\",\"password\":\"$PASSWORD\",\"full_name\":\"E2E Buyer\"}")
split_body_code "$RESP"
BUYER_ACCESS=$(json_get "$BODY" "access_token")
RESP=$(curl -s -w "\n%{http_code}" "$BASE/agents/$AGENT_ID" -H "Authorization: Bearer $BUYER_ACCESS")
split_body_code "$RESP"
echo "$BODY" | grep -q "$INSTR_SECRET" && check "D8: logged-in buyer cannot see instructions" "absent" "present" "$BODY" || check "D8: logged-in buyer cannot see instructions" "absent" "absent" ""

RESP=$(curl -s -w "\n%{http_code}" "$BASE/agents/$AGENT_ID" -H "Authorization: Bearer $SELF_CREATOR_ACCESS")
split_body_code "$RESP"
echo "$BODY" | grep -q "$INSTR_SECRET" && check "D8: another creator cannot see instructions" "absent" "present" "$BODY" || check "D8: another creator cannot see instructions" "absent" "absent" ""

RESP=$(curl -s -w "\n%{http_code}" "$BASE/agents/$AGENT_ID" -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
echo "$BODY" | grep -q "$INSTR_SECRET" && check "D8: owner GET /agents/{id} sees instructions" "true" "true" "" || check "D8: owner GET /agents/{id} sees instructions" "true" "false" "$BODY"

RESP=$(curl -s -w "\n%{http_code}" "$BASE/agents/$AGENT_ID" -H "Authorization: Bearer $ADMIN_ACCESS")
split_body_code "$RESP"
echo "$BODY" | grep -q "$INSTR_SECRET" && check "D8: admin GET /agents/{id} sees instructions" "true" "true" "" || check "D8: admin GET /agents/{id} sees instructions" "true" "false" "$BODY"

RESP=$(curl -s -w "\n%{http_code}" "$BASE/agents/mine" -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
echo "$BODY" | grep -q "$INSTR_SECRET" && check "D8: owner GET /agents/mine includes instructions" "true" "true" "" || check "D8: owner GET /agents/mine includes instructions" "true" "false" "$BODY"

# --- 18c. TASK-79 (Flyway V4): rag_config - chi chu agent/admin, o moi trang thai (agent dang published) ---
RAG_URL="$BASE/agents/$AGENT_ID/rag-config"
RESP=$(curl -s -w "\n%{http_code}" "$RAG_URL" -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
check "RAG: owner GET rag-config (chua cau hinh) -> 200" "200" "$CODE" "$BODY"
echo "$BODY" | grep -q '"rag_config":null' && check "RAG: chua cau hinh -> rag_config null" "true" "true" "" || check "RAG: chua cau hinh -> rag_config null" "true" "false" "$BODY"

RAG_BODY='{"kb_type":"vector","chunking":{"method":"recursive","params":{"chunk_size":800,"overlap":100}},"top_k":4,"pipeline":[{"step":"analyze_query","enabled":true}]}'
RESP=$(http PUT "$RAG_URL" "$RAG_BODY" -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
check "RAG: owner PUT rag-config tren agent published -> 200" "200" "$CODE" "$BODY"
echo "$BODY" | grep -q '"step":"call_llm","enabled":true' && check "RAG: pipeline duoc dien du buoc mac dinh" "true" "true" "" || check "RAG: pipeline duoc dien du buoc mac dinh" "true" "false" "$BODY"
echo "$BODY" | grep -q '"index_method"' && check "RAG: tra index_method cap he thong" "true" "true" "" || check "RAG: tra index_method cap he thong" "true" "false" "$BODY"

RESP=$(curl -s -w "\n%{http_code}" "$RAG_URL" -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
echo "$BODY" | grep -q '"method":"recursive"' && check "RAG: GET lai thay cau hinh da luu (jsonb)" "true" "true" "" || check "RAG: GET lai thay cau hinh da luu (jsonb)" "true" "false" "$BODY"

RESP=$(curl -s -w "\n%{http_code}" "$RAG_URL" -H "Authorization: Bearer $ADMIN_ACCESS")
split_body_code "$RESP"
check "RAG: admin GET rag-config -> 200" "200" "$CODE" "$BODY"

RESP=$(curl -s -w "\n%{http_code}" "$RAG_URL" -H "Authorization: Bearer $SELF_CREATOR_ACCESS")
split_body_code "$RESP"
check "RAG: creator khac GET rag-config (ABAC) -> 403" "403" "$CODE" "$BODY"
RESP=$(http PUT "$RAG_URL" "$RAG_BODY" -H "Authorization: Bearer $SELF_CREATOR_ACCESS")
split_body_code "$RESP"
check "RAG: creator khac PUT rag-config (ABAC) -> 403" "403" "$CODE" "$BODY"
RESP=$(curl -s -w "\n%{http_code}" "$RAG_URL" -H "Authorization: Bearer $BUYER_ACCESS")
split_body_code "$RESP"
check "RAG: nguoi mua GET rag-config -> 403" "403" "$CODE" "$BODY"
RESP=$(curl -s -w "\n%{http_code}" "$RAG_URL")
split_body_code "$RESP"
check "RAG: an danh GET rag-config -> 401" "401" "$CODE" "$BODY"

RESP=$(http PUT "$RAG_URL" '{"kb_type":"hybrid","chunking":{"method":"fixed"}}' -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
check "RAG: kb_type hybrid (vector + graph) -> 200 (CHECK V6)" "200" "$CODE" "$BODY"
echo "$BODY" | grep -q '"kb_type":"hybrid"' && check "RAG: GET lai thay kb_type hybrid" "true" "true" "" || check "RAG: GET lai thay kb_type hybrid" "true" "false" "$BODY"

RESP=$(http PUT "$RAG_URL" '{"kb_type":"sql","chunking":{"method":"recursive"}}' -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
check "RAG: kb_type sai -> 400" "400" "$CODE" "$BODY"
RESP=$(http PUT "$RAG_URL" '{"kb_type":"vector","chunking":{"method":"magic"}}' -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
check "RAG: chunking.method sai -> 400" "400" "$CODE" "$BODY"

# Thu truy hoi (khong goi LLM, khong tru credit): chi kiem ABAC/validation de khong ton embedding that
RT_URL="$RAG_URL/retrieval-test"
RESP=$(http POST "$RT_URL" '{"question":"hoc phi"}' -H "Authorization: Bearer $SELF_CREATOR_ACCESS")
split_body_code "$RESP"
check "RAG: creator khac thu truy hoi (ABAC) -> 403" "403" "$CODE" "$BODY"
RESP=$(http POST "$RT_URL" '{"question":"hoc phi"}' -H "Authorization: Bearer $BUYER_ACCESS")
split_body_code "$RESP"
check "RAG: nguoi mua thu truy hoi -> 403" "403" "$CODE" "$BODY"
RESP=$(http POST "$RT_URL" '{"question":"hoc phi"}')
split_body_code "$RESP"
check "RAG: an danh thu truy hoi -> 401" "401" "$CODE" "$BODY"
RESP=$(http POST "$RT_URL" '{"question": oops' -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
check "RAG: body JSON hong -> 400 (khong phai 500)" "400" "$CODE" "$BODY"
RESP=$(http POST "$RT_URL" '{"question":""}' -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
check "RAG: thu truy hoi cau hoi rong -> 400" "400" "$CODE" "$BODY"
RESP=$(http PUT "$RAG_URL" '{"kb_type":"vector"}' -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
check "RAG: thieu chunking -> 400" "400" "$CODE" "$BODY"

# TASK-80: ten phuong phap khop ai-service, tham so theo phuong phap, rang buoc pipeline
RESP=$(http PUT "$RAG_URL" '{"kb_type":"vector","chunking":{"method":"sentence"}}' -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
check "RAG: chunking.method 'sentence' (cu, khong con) -> 400" "400" "$CODE" "$BODY"
RESP=$(http PUT "$RAG_URL" '{"kb_type":"vector","chunking":{"method":"semantic","params":{"overlap":100}}}' -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
check "RAG: semantic khong co overlap -> 400" "400" "$CODE" "$BODY"
RESP=$(http PUT "$RAG_URL" '{"kb_type":"vector","chunking":{"method":"fixed"},"pipeline":[{"step":"retrieve","enabled":false}]}' -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
check "RAG: build_context bat ma retrieve tat -> 400" "400" "$CODE" "$BODY"
RESP=$(http PUT "$RAG_URL" '{"kb_type":"vector","chunking":{"method":"structure","params":{"chunk_size":800,"min_size":200}},"pipeline":[{"step":"call_llm","enabled":false}]}' -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
check "RAG: structure + chi truy hoi (call_llm tat) -> 200" "200" "$CODE" "$BODY"

# D21 (c): pipeline module doi thu tu duoc; sai luat thu tu / tham so -> 400 kem ten luat
PIPE_OK='{"kb_type":"vector","chunking":{"method":"fixed","params":{"chunk_size":800}},"top_k":4,"pipeline":[{"step":"rewrite_query","enabled":true,"params":{"use_history":false}},{"step":"detect_language","enabled":true},{"step":"retrieve","enabled":true,"params":{"context_chars":3000}},{"step":"filter_relevance","enabled":true,"params":{"max_distance":0.6}},{"step":"build_context","enabled":true},{"step":"call_llm","enabled":true}]}'
RESP=$(http PUT "$RAG_URL" "$PIPE_OK" -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
check "RAG pipeline: doi thu tu hop le (rewrite truoc detect, filter sau retrieve) -> 200" "200" "$CODE" "$BODY"
echo "$BODY" | grep -q '"step":"rewrite_query".*"step":"detect_language".*"step":"retrieve"' && check "RAG pipeline: thu tu creator chon duoc giu nguyen" "true" "true" "" || check "RAG pipeline: thu tu creator chon duoc giu nguyen" "true" "false" "$BODY"
echo "$BODY" | grep -q '"context_chars":3000' && check "RAG pipeline: tham so module duoc luu" "true" "true" "" || check "RAG pipeline: tham so module duoc luu" "true" "false" "$BODY"

PIPE_BAD='{"kb_type":"vector","chunking":{"method":"fixed","params":{"chunk_size":800}},"top_k":4,"pipeline":[{"step":"filter_relevance","enabled":true},{"step":"retrieve","enabled":true},{"step":"build_context","enabled":true},{"step":"call_llm","enabled":true}]}'
RESP=$(http PUT "$RAG_URL" "$PIPE_BAD" -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
check "RAG pipeline: filter_relevance truoc retrieve -> 400" "400" "$CODE" "$BODY"
echo "$BODY" | grep -q 'must come before' && check "RAG pipeline: loi neu ro luat thu tu" "true" "true" "" || check "RAG pipeline: loi neu ro luat thu tu" "true" "false" "$BODY"

PIPE_LAST='{"kb_type":"vector","chunking":{"method":"fixed","params":{"chunk_size":800}},"top_k":4,"pipeline":[{"step":"call_llm","enabled":true},{"step":"retrieve","enabled":true}]}'
RESP=$(http PUT "$RAG_URL" "$PIPE_LAST" -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
check "RAG pipeline: call_llm khong o cuoi -> 400" "400" "$CODE" "$BODY"

PIPE_PARAM='{"kb_type":"vector","chunking":{"method":"fixed","params":{"chunk_size":800}},"top_k":4,"pipeline":[{"step":"retrieve","enabled":true,"params":{"top_k":99}},{"step":"call_llm","enabled":true}]}'
RESP=$(http PUT "$RAG_URL" "$PIPE_PARAM" -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
check "RAG pipeline: tham so ngoai khoang (top_k=99) -> 400" "400" "$CODE" "$BODY"

PIPE_OLD='{"kb_type":"vector","chunking":{"method":"fixed","params":{"chunk_size":800}},"top_k":4,"pipeline":[{"step":"analyze_query","enabled":true},{"step":"retrieve","enabled":true},{"step":"build_context","enabled":true},{"step":"call_llm","enabled":true}]}'
RESP=$(http PUT "$RAG_URL" "$PIPE_OLD" -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
check "RAG pipeline: cau hinh 4 buoc cu (analyze_query) van hop le -> 200" "200" "$CODE" "$BODY"
echo "$BODY" | grep -q '"step":"rewrite_query","enabled":true' && check "RAG pipeline: analyze_query duoc doi thanh rewrite_query" "true" "true" "" || check "RAG pipeline: analyze_query duoc doi thanh rewrite_query" "true" "false" "$BODY"

RESP=$(curl -s -w "\n%{http_code}" "$BASE/agents/$AGENT_ID")
split_body_code "$RESP"
echo "$BODY" | grep -q 'rag_config\|kb_type' && check "RAG: GET /agents/{id} cong khai khong lo rag_config" "absent" "present" "$BODY" || check "RAG: GET /agents/{id} cong khai khong lo rag_config" "absent" "absent" ""

RESP=$(curl -s -w "\n%{http_code}" -X DELETE "$RAG_URL" -H "Authorization: Bearer $ADMIN_ACCESS")
split_body_code "$RESP"
check "RAG: admin DELETE rag-config -> 204" "204" "$CODE" "$BODY"
RESP=$(curl -s -w "\n%{http_code}" "$RAG_URL" -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
echo "$BODY" | grep -q '"rag_config":null' && check "RAG: sau DELETE -> rag_config null" "true" "true" "" || check "RAG: sau DELETE -> rag_config null" "true" "false" "$BODY"

# H5: module web_search
PIPE_WEB='{"kb_type":"vector","chunking":{"method":"fixed"},"pipeline":[{"step":"retrieve","enabled":true},{"step":"filter_relevance","enabled":true},{"step":"build_context","enabled":true},{"step":"web_search","enabled":true},{"step":"call_llm","enabled":true}]}'
RESP=$(http PUT "$RAG_URL" "$PIPE_WEB" -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
check "RAG pipeline: web_search sau filter_relevance -> 200" "200" "$CODE" "$BODY"
PIPE_WEB_BAD='{"kb_type":"vector","chunking":{"method":"fixed"},"pipeline":[{"step":"retrieve","enabled":true},{"step":"filter_relevance","enabled":false},{"step":"web_search","enabled":true},{"step":"call_llm","enabled":true}]}'
RESP=$(http PUT "$RAG_URL" "$PIPE_WEB_BAD" -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
check "RAG pipeline: web_search khong co filter_relevance -> 400" "400" "$CODE" "$BODY"

# --- 18d. K3: nguoi mua dinh kem file vao hoi thoai (POST/GET/DELETE /conversations/{id}/files) ---
# Mua agent qua Mock Payment (webhook ky HMAC) de mo hoi thoai. Upload txt nho -> ai-service embedding 1 lan
# (text-embedding-3-small, vai token); ai-service khong chay thi file chuyen failed, cac check van dung.
MOCK_SECRET="${MOCK_WEBHOOK_SECRET:-dev-only-mock-webhook-secret}"
RESP=$(http POST "$BASE/agents/$AGENT_ID/purchases" '{"payment_method":"mock"}' -H "Authorization: Bearer $BUYER_ACCESS")
split_body_code "$RESP"
K3_TX=$(json_get "$BODY" "transaction_ref")
K3_WH="{\"transaction_ref\":\"$K3_TX\",\"result\":\"success\"}"
K3_SIG=$(printf '%s' "$K3_WH" | openssl dgst -sha256 -hmac "$MOCK_SECRET" | awk '{print $NF}')
curl -s -o /dev/null -X POST "$BASE/payments/webhook/mock" -H "Content-Type: application/json" \
  -H "X-Webhook-Signature: $K3_SIG" -d "$K3_WH"
RESP=$(http POST "$BASE/conversations" "{\"agent_id\":\"$AGENT_ID\"}" -H "Authorization: Bearer $BUYER_ACCESS")
split_body_code "$RESP"
check "K3: buyer mo hoi thoai sau khi mua -> 201" "201" "$CODE" "$BODY"
K3_CONV=$(json_get "$BODY" "id")
FILES_URL="$BASE/conversations/$K3_CONV/files"

PIPE_NOWEB='{"kb_type":"vector","chunking":{"method":"fixed"},"pipeline":[{"step":"retrieve","enabled":true},{"step":"filter_relevance","enabled":true},{"step":"web_search","enabled":false},{"step":"call_llm","enabled":true}]}'
RESP=$(http PUT "$RAG_URL" "$PIPE_NOWEB" -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
RESP=$(http POST "$BASE/conversations/$K3_CONV/messages" '{"content":"hoc phi","web_search":true}' -H "Authorization: Bearer $BUYER_ACCESS")
split_body_code "$RESP"
check "web_search=true khi agent tat module -> 400" "400" "$CODE" "$BODY"
# Duong dan tuong doi: curl ban Windows khong doc duoc duong dan /tmp cua git-bash trong -F file=@...
K3_TXT="e2e-k3-${RUN_ID}.txt"
printf 'Ghi chu rieng cua nguoi mua %s: ma don hang E2E-%s.\n' "$RUN_ID" "$RUN_ID" > "$K3_TXT"

RESP=$(curl -s -w "\n%{http_code}" -X POST "$FILES_URL" -H "Authorization: Bearer $BUYER_ACCESS" \
  -F "file=@$K3_TXT;filename=ghi-chu.txt;type=text/plain")
split_body_code "$RESP"
check "K3: chu hoi thoai upload file -> 202" "202" "$CODE" "$BODY"
K3_FILE=$(json_get "$BODY" "id")
echo "$BODY" | grep -q '"requested_method":"auto"' && check "K3: file nguoi mua luon cat auto" "true" "true" "" || check "K3: file nguoi mua luon cat auto" "true" "false" "$BODY"

RESP=$(curl -s -w "\n%{http_code}" -X POST "$FILES_URL" -H "Authorization: Bearer $BUYER_ACCESS" \
  -F "file=@$K3_TXT;filename=virus.exe;type=application/octet-stream")
split_body_code "$RESP"
check "K3: upload file khong phai pdf/txt -> 400" "400" "$CODE" "$BODY"

RESP=$(http GET "$FILES_URL" "" -H "Authorization: Bearer $BUYER_ACCESS")
split_body_code "$RESP"
check "K3: chu hoi thoai GET files -> 200" "200" "$CODE" "$BODY"
echo "$BODY" | grep -q '"file_name":"ghi-chu.txt"' && check "K3: danh sach co file vua upload" "true" "true" "" || check "K3: danh sach co file vua upload" "true" "false" "$BODY"

for WHO in "SELF_CREATOR_ACCESS:nguoi khac" "CREATOR_ACCESS:chu agent"; do
  VAR="${WHO%%:*}"; LABEL="${WHO#*:}"; TOKEN="${!VAR}"
  RESP=$(http GET "$FILES_URL" "" -H "Authorization: Bearer $TOKEN")
  split_body_code "$RESP"
  check "K3: $LABEL GET files hoi thoai cua buyer -> 403" "403" "$CODE" "$BODY"
  RESP=$(curl -s -w "\n%{http_code}" -X POST "$FILES_URL" -H "Authorization: Bearer $TOKEN" \
    -F "file=@$K3_TXT;filename=x.txt;type=text/plain")
  split_body_code "$RESP"
  check "K3: $LABEL upload vao hoi thoai cua buyer -> 403" "403" "$CODE" "$BODY"
  RESP=$(http DELETE "$FILES_URL/$K3_FILE" "" -H "Authorization: Bearer $TOKEN")
  split_body_code "$RESP"
  check "K3: $LABEL xoa file cua buyer -> 403" "403" "$CODE" "$BODY"
done
RESP=$(http GET "$FILES_URL" "")
split_body_code "$RESP"
check "K3: an danh GET files -> 401" "401" "$CODE" "$BODY"
RESP=$(http GET "$BASE/agents/$AGENT_ID/knowledge-base" "" -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
echo "$BODY" | grep -q 'ghi-chu.txt' && check "K3: kho cua agent khong chua file nguoi mua" "absent" "present" "$BODY" || check "K3: kho cua agent khong chua file nguoi mua" "absent" "absent" ""

# Doi file het processing (ready hoac failed) roi xoa; processing thi xoa tra 409.
for i in $(seq 1 30); do
  RESP=$(http GET "$FILES_URL" "" -H "Authorization: Bearer $BUYER_ACCESS")
  split_body_code "$RESP"
  echo "$BODY" | grep -q '"status":"processing"' || break
  sleep 1
done
RESP=$(http DELETE "$FILES_URL/$K3_FILE" "" -H "Authorization: Bearer $BUYER_ACCESS")
split_body_code "$RESP"
check "K3: chu hoi thoai xoa file -> 204" "204" "$CODE" "$BODY"
RESP=$(http GET "$FILES_URL" "" -H "Authorization: Bearer $BUYER_ACCESS")
split_body_code "$RESP"
check "K3: sau khi xoa danh sach rong" "[]" "$BODY" "$BODY"
RESP=$(http DELETE "$FILES_URL/$K3_FILE" "" -H "Authorization: Bearer $BUYER_ACCESS")
split_body_code "$RESP"
check "K3: xoa lai file da xoa -> 404" "404" "$CODE" "$BODY"
rm -f "$K3_TXT"

# --- 19. PATCH published agent by owner -> 409 ---
RESP=$(curl -s -w "\n%{http_code}" -X PATCH "$BASE/agents/$AGENT_ID" \
  -H "Authorization: Bearer $CREATOR_ACCESS" -H "Content-Type: application/json" \
  -d '{"title":"Changed"}')
split_body_code "$RESP"
check "PATCH published agent (owner) -> 409" "409" "$CODE" "$BODY"

# --- 20. PATCH by non-owner -> 403 (ABAC) ---
RESP=$(curl -s -w "\n%{http_code}" -X PATCH "$BASE/agents/$AGENT_ID" \
  -H "Authorization: Bearer $ADMIN_ACCESS" -H "Content-Type: application/json" \
  -d '{"title":"Hacked"}')
split_body_code "$RESP"
check "PATCH agent by non-owner (ABAC) -> 403" "403" "$CODE" "$BODY"

# --- 21. Unpublish by owner -> 200 ---
RESP=$(curl -s -w "\n%{http_code}" -X POST "$BASE/agents/$AGENT_ID/unpublish" -H "Authorization: Bearer $CREATOR_ACCESS")
split_body_code "$RESP"
check "POST /agents/{id}/unpublish (owner) -> 200" "200" "$CODE" "$BODY"
echo "$BODY" | grep -q '"status":"unpublished"' && check "agent status after unpublish = unpublished" "true" "true" "" || check "agent status after unpublish = unpublished" "true" "false" "$BODY"

# --- 22. Admin: list users, update status ---
RESP=$(curl -s -w "\n%{http_code}" "$BASE/admin/users?page=0&size=50" -H "Authorization: Bearer $ADMIN_ACCESS")
split_body_code "$RESP"
check "admin GET /admin/users -> 200" "200" "$CODE" "$BODY"
echo "$BODY" | grep -q "$USER_EMAIL" && check "admin user list includes our test user" "true" "true" "" || check "admin user list includes our test user" "true" "false" "$BODY"

# --- 22b. Admin users: search, pagination, self-ban guard ---
RESP=$(curl -s -w "\n%{http_code}" "$BASE/admin/users?q=$USER_EMAIL" -H "Authorization: Bearer $ADMIN_ACCESS")
split_body_code "$RESP"
check "admin search q=<email> -> 200" 200 "$CODE" "$BODY"
echo "$BODY" | grep -q "$USER_EMAIL" && check "search finds the user by email" yes yes "" || check "search finds the user by email" yes no "$BODY"
echo "$BODY" | grep -q '"total_elements":1' && check "search narrows the result set to 1 match" yes yes "" || check "search narrows the result set to 1 match" yes no "$BODY"
RESP=$(curl -s -w "\n%{http_code}" "$BASE/admin/users?page=0&size=1" -H "Authorization: Bearer $ADMIN_ACCESS")
split_body_code "$RESP"
echo "$BODY" | grep -q '"size":1' && check "pagination honours size" yes yes "" || check "pagination honours size" yes no "$BODY"
RESP=$(curl -s -w "\n%{http_code}" -X PATCH "$BASE/admin/users/$ADMIN_ID/status" -H "Authorization: Bearer $ADMIN_ACCESS" -H "Content-Type: application/json" -d '{"status":"banned"}')
split_body_code "$RESP"
check "admin cannot ban their own account -> 403" 403 "$CODE" "$BODY"

# --- 23. Register a third "other" user for ban test ---
RESP=$(curl -s -w "\n%{http_code}" -X POST "$BASE/auth/register" \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"$OTHER_EMAIL\",\"password\":\"$PASSWORD\",\"full_name\":\"E2E Other\"}")
split_body_code "$RESP"
OTHER_ID=$(json_get_nested_id "$BODY")

# --- 24. Admin bans the other user ---
RESP=$(curl -s -w "\n%{http_code}" -X PATCH "$BASE/admin/users/$OTHER_ID/status" \
  -H "Authorization: Bearer $ADMIN_ACCESS" -H "Content-Type: application/json" \
  -d '{"status":"banned"}')
split_body_code "$RESP"
check "admin PATCH /admin/users/{id}/status (ban) -> 200" "200" "$CODE" "$BODY"
echo "$BODY" | grep -q '"status":"banned"' && check "user status updated to banned" "true" "true" "" || check "user status updated to banned" "true" "false" "$BODY"

# --- 25. Banned user cannot login -> 401 ---
RESP=$(curl -s -w "\n%{http_code}" -X POST "$BASE/auth/login" \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"$OTHER_EMAIL\",\"password\":\"$PASSWORD\"}")
split_body_code "$RESP"
check "banned user login -> 401" "401" "$CODE" "$BODY"

# --- 26. Logout revokes refresh token ---
RESP=$(curl -s -w "\n%{http_code}" -b "$COOKIE_JAR" -c "$COOKIE_JAR" -X POST "$BASE/auth/logout" \
  -H "Authorization: Bearer $USER_ACCESS")
split_body_code "$RESP"
check "POST /auth/logout -> 204" "204" "$CODE" "$BODY"

RESP=$(curl -s -w "\n%{http_code}" -b "$COOKIE_JAR" -X POST "$BASE/auth/refresh")
split_body_code "$RESP"
check "POST /auth/refresh after logout (revoked) -> 401" "401" "$CODE" "$BODY"

# --- 26b. Logout must work with an EXPIRED/absent access token (regression: was a 500 via null principal,
#          leaving the refresh cookie alive so the session silently came back on the next page load) ---
COOKIE_JAR2=$(mktemp)
curl -s -c "$COOKIE_JAR2" -o /dev/null -X POST "$BASE/auth/login" -H "Content-Type: application/json" \
  -d "{\"email\":\"$USER_EMAIL\",\"password\":\"$PASSWORD\"}"
RESP=$(curl -s -w "\n%{http_code}" -b "$COOKIE_JAR2" -c "$COOKIE_JAR2" -X POST "$BASE/auth/logout")
split_body_code "$RESP"
check "logout with NO access token (expired) -> 204, not 500" "204" "$CODE" "$BODY"
RESP=$(curl -s -w "\n%{http_code}" -b "$COOKIE_JAR2" -X POST "$BASE/auth/refresh")
split_body_code "$RESP"
check "session is dead after token-less logout (refresh -> 401)" "401" "$CODE" "$BODY"
RESP=$(curl -s -w "\n%{http_code}" -X POST "$BASE/auth/logout" -H "Authorization: Bearer not.a.jwt")
split_body_code "$RESP"
check "logout with garbage token and no cookie is idempotent -> 204" "204" "$CODE" "$BODY"
rm -f "$COOKIE_JAR2"

# --- 27a. Unmapped route within a public (permitAll) prefix -> 404 (not 500) ---
RESP=$(curl -s -w "\n%{http_code}" "$BASE/auth/no-such-endpoint")
split_body_code "$RESP"
check "unmapped route under permitAll prefix -> 404" "404" "$CODE" "$BODY"

# --- 27b. Unmapped route outside any permitAll rule -> 401 (security rejects before routing, by design) ---
RESP=$(curl -s -w "\n%{http_code}" "$BASE/no-such-route")
split_body_code "$RESP"
check "unmapped route requiring auth -> 401 (not 500)" "401" "$CODE" "$BODY"

rm -f "$COOKIE_JAR"

echo ""
echo "==================================================================="
echo " RESULTS"
echo "==================================================================="
for r in "${RESULTS[@]}"; do
  echo "$r"
done
echo ""
echo "-------------------------------------------------------------------"
echo "TOTAL: $((PASS+FAIL))  PASS: $PASS  FAIL: $FAIL"
echo "-------------------------------------------------------------------"

if [ "$FAIL" -gt 0 ]; then
  exit 1
fi
exit 0
