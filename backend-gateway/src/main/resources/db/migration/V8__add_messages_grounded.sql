-- D21 "uu tien tai lieu": cau tra loi co dua tren tai lieu cua agent khong.
-- TRUE = co doan tai lieu lien quan trong ngu canh; FALSE = agent co tai lieu nhung khong doan nao du lien quan
-- (cau tra loi mo dau bang cau "Tai lieu cua agent khong co thong tin..." roi tra loi bang kien thuc chung);
-- NULL = khong dung RAG hoac khong xac dinh.
ALTER TABLE messages ADD COLUMN grounded boolean;
