-- H5: luot "Tim tren web" (kieu NotebookLM) va goi y sau cau tu choi.
-- Phi moi luot search cua nha cung cap: don vi rieng trong model_pricing, chi tinh vao cost_upstream.
-- Gia tri enum moi KHONG dung duoc trong cung transaction, nen dong gia nam o V13.
ALTER TYPE unit_type ADD VALUE IF NOT EXISTS 'web_search_call';

ALTER TABLE messages ADD COLUMN suggestions jsonb;
