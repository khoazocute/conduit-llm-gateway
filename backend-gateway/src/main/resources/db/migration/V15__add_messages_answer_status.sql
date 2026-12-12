-- Hop dong tra loi RAG: trang thai model bao o dong cuoi, da duoc backend kiem tra.
-- ANSWERED / PARTIAL / INSUFFICIENT_EVIDENCE / UNKNOWN (thieu hoac sai dinh dang); NULL = khong dung tai lieu.
ALTER TABLE messages ADD COLUMN answer_status varchar(30);
