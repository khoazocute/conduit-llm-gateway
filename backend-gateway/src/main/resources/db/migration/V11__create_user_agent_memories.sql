-- K2 (bo nho dai han): thong tin ben vung ve NGUOI DUNG ma agent ghi nho qua cac hoi thoai (ten, so thich, muc tieu,
-- ngu canh). Moi muc thuoc dung MOT cap (user_id, agent_id): agent khac va nguoi dung khac khong bao gio doc duoc.
-- Xoa user/agent thi xoa luon bo nho (du lieu ca nhan); xoa tin nhan nguon thi chi bo lien ket.
CREATE TABLE user_agent_memories (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    agent_id uuid NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    content text NOT NULL,
    embedding vector(1536) NOT NULL,
    source_message_id uuid REFERENCES messages(id) ON DELETE SET NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

-- Moi truy van deu loc theo (user_id, agent_id); so muc moi cap nho (gioi han o backend) nen quet chinh xac, khong
-- can index vector.
CREATE INDEX idx_user_agent_memories_user_agent ON user_agent_memories (user_id, agent_id);
