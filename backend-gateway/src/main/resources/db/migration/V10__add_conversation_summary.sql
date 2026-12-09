-- K1 (bo nho ngan han): tom tat cuon chieu phan hoi thoai da ra khoi cua so N tin nhan gan nhat.
-- summary = tom tat (gpt-4o-mini, ai-service /summarize), summary_upto = created_at cua tin nhan MOI NHAT da duoc
-- tom tat. NULL = chua co tom tat (hoi thoai ngan hon cua so, hoac tom tat chua chay / loi -> chi dung cua so).
ALTER TABLE conversations ADD COLUMN summary text;
ALTER TABLE conversations ADD COLUMN summary_upto timestamptz;
