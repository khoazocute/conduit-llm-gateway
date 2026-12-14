"""Sinh ban dau cho 3 so do draw.io cua bao cao: Hinh 4.6, 4.11 va topology toan he thong.

Chay: python experiments/analysis/make_drawio.py <thu muc node_modules co simple-icons va lucide-static>
Icon duoc nhung thang vao file .drawio. CANH BAO: chay lai se GHI DE moi chinh sua tay trong .drawio.
"""
from __future__ import annotations

import base64
import re
import sys
from pathlib import Path
from xml.sax.saxutils import quoteattr

OUT = Path(__file__).resolve().parents[2] / "docs" / "figures" / "drawio"
FONT = "Helvetica"

INK = "#1F2A37"
MUTED = "#4B5563"
TEAL = "#0F766E"
PURPLE = "#5B4B8A"
GRAY = "#6B7280"
CARD_FILL, CARD_LINE = "#EEF5F2", "#B7D3C8"
CHIP_FILL, CHIP_LINE = "#FFFFFF", "#D5E5DE"
SOFT_FILL, SOFT_LINE = "#F4F2F9", "#CFC8E3"
DATA_FILL, DATA_LINE = "#EFF4F7", "#C3D3DD"

BRAND = {
    "nextdotjs": "#000000", "react": "#087EA4", "springboot": "#6DB33F", "postgresql": "#4169E1",
    "redis": "#DC382D", "neo4j": "#4581C3", "docker": "#2496ED", "githubactions": "#2088FF",
    "python": "#3776AB", "fastapi": "#009688", "openai": "#10A37F", "anthropic": "#191919",
    "googlegemini": "#8E75B2", "tailwindcss": "#06B6D4",
}


class Diagram:
    def __init__(self, icons: Path, width: int, height: int):
        self.icons, self.width, self.height = icons, width, height
        self.cells: list[str] = []
        self.n = 1

    def _id(self) -> str:
        self.n += 1
        return f"c{self.n}"

    def vertex(self, x, y, w, h, style: str, value: str = "") -> str:
        cid = self._id()
        self.cells.append(
            f'<mxCell id="{cid}" value={quoteattr(value)} style={quoteattr(style)} vertex="1" parent="1">'
            f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>'
        )
        return cid

    def box(self, x, y, w, h, fill=CARD_FILL, line=CARD_LINE, dashed=False, value="", size=13,
            color=INK, bold=False, arc=8, valign="middle", align="center") -> str:
        style = (
            f"rounded=1;absoluteArcSize=1;arcSize={arc * 2};whiteSpace=wrap;html=1;fillColor={fill};"
            f"strokeColor={line};fontFamily={FONT};fontSize={size};fontColor={color};fontStyle={1 if bold else 0};"
            f"verticalAlign={valign};align={align};spacing=6;"
        )
        if dashed:
            style += "dashed=1;dashPattern=6 4;"
        return self.vertex(x, y, w, h, style, value)

    def text(self, x, y, w, h, value, size=13, color=INK, bold=False, align="left") -> str:
        style = (
            f"text;html=1;whiteSpace=wrap;fontFamily={FONT};fontSize={size};fontColor={color};"
            f"fontStyle={1 if bold else 0};align={align};verticalAlign=middle;spacing=0;"
        )
        return self.vertex(x, y, w, h, style, value)

    def icon(self, x, y, name: str, size=22, color=TEAL) -> str:
        brand = name in BRAND
        path = self.icons / ("simple-icons/icons" if brand else "lucide-static/icons") / f"{name}.svg"
        svg = re.sub(r"<!--.*?-->", "", path.read_text(encoding="utf-8"), flags=re.S).strip()
        if brand:
            svg = svg.replace("<svg ", f'<svg fill="{BRAND[name]}" width="24" height="24" ', 1)
        else:
            svg = svg.replace("currentColor", color)
        data = base64.b64encode(svg.encode("utf-8")).decode("ascii")
        style = f"shape=image;html=1;imageAspect=1;aspect=fixed;image=data:image/svg+xml,{data};"
        return self.vertex(x, y, size, size, style)

    def card(self, x, y, w, h, title: str, icon: str | None = None, fill=CARD_FILL, line=CARD_LINE,
             title_size=19, title_color=INK) -> str:
        cid = self.box(x, y, w, h, fill, line)
        tx = x + 16
        if icon:
            self.icon(x + 16, y + 13, icon, 26)
            tx = x + 52
        self.text(tx, y + 10, w - (tx - x) - 10, 32, title, title_size, title_color, True)
        return cid

    def chip(self, x, y, w, h, label: str, icon: str | None = None, dashed=False, size=13,
             fill=CHIP_FILL, line=CHIP_LINE, color=INK) -> str:
        cid = self.box(x, y, w, h, fill, line, dashed, arc=6)
        tx = x + 8
        if icon:
            self.icon(x + 10, y + (h - 20) / 2, icon, 20)
            tx = x + 38
        self.text(tx, y, w - (tx - x) - 6, h, label, size, color, False, "left" if icon else "center")
        return cid

    def edge(self, src, dst, label="", color=TEAL, dashed=False, exit_=None, entry=None, points=(),
             label_pos=0.0, label_dx=0, label_dy=0, width=1.8) -> None:
        style = (
            f"edgeStyle=orthogonalEdgeStyle;rounded=1;arcSize=8;html=1;strokeColor={color};strokeWidth={width};"
            f"fontFamily={FONT};fontSize=12;fontStyle=1;fontColor={color};endArrow=block;endFill=1;endSize=6;"
            f"labelBackgroundColor=#FFFFFF;jumpStyle=arc;"
        )
        if dashed:
            style += "dashed=1;dashPattern=6 4;"
        for prefix, point in (("exit", exit_), ("entry", entry)):
            if point:
                style += f"{prefix}X={point[0]};{prefix}Y={point[1]};{prefix}Dx=0;{prefix}Dy=0;"
        way = "".join(f'<mxPoint x="{px}" y="{py}"/>' for px, py in points)
        way = f'<Array as="points">{way}</Array>' if way else ""
        cid = self._id()
        self.cells.append(
            f'<mxCell id="{cid}" value={quoteattr(label)} style={quoteattr(style)} edge="1" parent="1" '
            f'source="{src}" target="{dst}"><mxGeometry x="{label_pos}" relative="1" as="geometry">{way}'
            f'<mxPoint x="{label_dx}" y="{label_dy}" as="offset"/></mxGeometry></mxCell>'
        )

    def save(self, name: str, title: str) -> None:
        OUT.mkdir(parents=True, exist_ok=True)
        xml = (
            f'<mxfile host="app.diagrams.net"><diagram id="{name}" name={quoteattr(title)}>'
            f'<mxGraphModel dx="1200" dy="800" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" '
            f'arrows="1" fold="1" page="1" pageScale="1" pageWidth="{self.width}" pageHeight="{self.height}" '
            f'math="0" shadow="0"><root><mxCell id="0"/><mxCell id="1" parent="0"/>'
            + "".join(self.cells)
            + "</root></mxGraphModel></diagram></mxfile>"
        )
        (OUT / f"{name}.drawio").write_text(xml, encoding="utf-8", newline="\n")


def topology(icons: Path) -> None:
    d = Diagram(icons, 1600, 1000)
    d.icon(40, 18, "network", 40)
    d.text(92, 14, 700, 48, "Conduit / Kiến trúc hệ thống", 30, INK, True)
    d.text(1040, 24, 60, 30, "CI/CD", 14, GRAY, True, "right")
    ci = d.chip(1112, 22, 170, 34, "GitHub Actions", "githubactions")
    dk = d.chip(1322, 22, 238, 34, "Docker Compose (dev)", "docker")
    d.edge(ci, dk, color=GRAY, exit_=(1, 0.5), entry=(0, 0.5))
    d.box(40, 68, 1520, 1, "#D1D5DB", "#D1D5DB", arc=0)

    buyer = d.chip(60, 90, 240, 40, "Buyer: mua agent và chat", "user", fill=SOFT_FILL, line=SOFT_LINE)
    creator = d.chip(340, 90, 270, 40, "Creator: tạo agent, cấu hình RAG", "user-cog", fill=SOFT_FILL, line=SOFT_LINE)
    admin = d.chip(650, 90, 250, 40, "Admin: duyệt, API key, bảng giá", "shield-check", fill=SOFT_FILL, line=SOFT_LINE)

    fe = d.card(40, 170, 880, 80, "Frontend Portal", "nextdotjs", "#FFFFFF")
    d.text(56, 212, 320, 26, "Sàn agent · Chat · Ví · Dashboard · Admin", 13, MUTED)
    d.chip(520, 188, 110, 36, "Next.js", "nextdotjs")
    d.chip(642, 188, 100, 36, "React", "react")
    d.chip(754, 188, 150, 36, "Tailwind CSS", "tailwindcss")
    for actor, x in ((buyer, 180), (creator, 475), (admin, 775)):
        d.edge(actor, fe, color=GRAY, exit_=(0.5, 1), entry=(round((x - 40) / 880, 3), 0))

    pay = d.card(1240, 170, 320, 80, "Mock Payment", "credit-card", "#FFFFFF", SOFT_LINE)
    d.text(1256, 212, 290, 26, "Cổng thanh toán giả lập", 13, MUTED)

    be = d.card(40, 310, 580, 260, "Backend Gateway", "springboot")
    d.text(400, 322, 200, 26, "Spring Boot 3 · Java", 12, MUTED, False, "right")
    chips = [
        ("JWT + ABAC", "key"), ("Sàn agent, duyệt bài", "list-checks"),
        ("Ví credit, tính phí", "wallet"), ("Webhook HMAC, idempotent", "webhook"),
        ("Chat SSE, Provider Adapter", "message-square"), ("Pipeline RAG, truy hồi", "layers"),
    ]
    for i, (label, ic) in enumerate(chips):
        d.chip(58 + (i % 2) * 278, 362 + (i // 2) * 66, 266, 52, label, ic, size=14)

    ai = d.card(760, 350, 420, 220, "AI Service", "fastapi")
    d.text(1000, 362, 164, 26, "Python · FastAPI", 12, MUTED, False, "right")
    chips = [
        ("Chia đoạn", "scissors"), ("Embedding", "cpu"), ("Trích đồ thị", "git-branch"),
        ("Phân tích câu hỏi", "search"), ("Bộ nhớ hội thoại", "brain"), ("Gợi ý câu hỏi", "message-square"),
    ]
    for i, (label, ic) in enumerate(chips):
        d.chip(774 + (i % 2) * 200, 398 + (i // 2) * 54, 192, 44, label, ic)

    web = d.card(1240, 290, 320, 66, "Tavily · tìm kiếm web", "globe", "#FFFFFF", SOFT_LINE, 16)

    d.box(40, 640, 1160, 340, "#FAFCFB", "#94A3B8", dashed=True, arc=12)
    d.icon(56, 652, "docker", 26)
    d.text(90, 650, 500, 30, "Hạ tầng chạy bằng Docker Compose", 17, INK, True)

    data = d.card(60, 694, 640, 268, "Lớp dữ liệu", "database", DATA_FILL, DATA_LINE)
    pg = d.chip(80, 748, 296, 92, "", None)
    d.icon(92, 778, "postgresql", 32)
    d.text(136, 756, 232, 76, "<b>PostgreSQL + pgvector</b><br>Nghiệp vụ, vector kb_chunks (HNSW)", 13)
    nj = d.chip(392, 748, 290, 92, "", None)
    d.icon(404, 778, "neo4j", 32)
    d.text(448, 756, 226, 76, "<b>Neo4j</b><br>Đồ thị thực thể và quan hệ", 13)
    d.chip(80, 856, 296, 90, "", None)
    d.icon(92, 885, "redis", 32)
    d.text(136, 864, 232, 74, "<b>Redis</b><br>Phiên refresh token", 13)
    d.chip(392, 856, 290, 90, "", None)
    d.icon(404, 885, "hard-drive", 32)
    d.text(448, 864, 226, 74, "<b>SeaweedFS (S3)</b><br>Tệp tài liệu tải lên", 13)

    px = d.card(760, 694, 420, 268, "Routing proxy", "route")
    d.chip(780, 746, 380, 64, "<b>LiteLLM</b> (đang dùng)<br>cost-based routing, fallbacks", "zap", line=TEAL)
    d.chip(780, 826, 184, 54, "Bifrost", "arrow-right-left", dashed=True)
    d.chip(976, 826, 184, 54, "Portkey", "arrow-right-left", dashed=True)
    d.text(780, 892, 380, 50, "Bifrost và Portkey: chỉ dùng trong thực nghiệm so sánh ba proxy", 12, MUTED, False, "center")

    llm = d.card(1240, 718, 320, 222, "LLM Providers", None, "#FFFFFF", SOFT_LINE)
    for i, (label, ic) in enumerate((("OpenAI", "openai"), ("Anthropic", "anthropic"), ("Google Gemini", "googlegemini"))):
        d.chip(1260, 768 + i * 54, 280, 44, label, ic, size=14)

    d.edge(fe, be, "REST · SSE · JWT", exit_=(0.318, 1), entry=(0.483, 0))
    d.edge(pay, be, "Webhook HMAC", PURPLE, exit_=(0, 0.7), entry=(0.9, 0),
           points=[(980, 226), (980, 278), (562, 278)], label_pos=0.2)
    d.edge(be, web, "Tìm web (khi người dùng chọn)", PURPLE, exit_=(1, 0.05), entry=(0, 0.5),
           points=[(660, 323)], label_pos=0.1)
    d.edge(be, ai, "HTTP nội bộ", exit_=(1, 0.5), entry=(0, 0.409))
    d.edge(be, data, "Đọc / ghi", exit_=(0.655, 1), entry=(0.5625, 0), label_pos=-0.2)
    d.edge(be, px, "Gọi LLM", exit_=(1, 0.85), entry=(0, 0.3),
           points=[(730, 531), (730, 774)], label_pos=-0.3)
    d.edge(ai, nj, "Đồ thị", exit_=(0.1, 1), entry=(0.5, 0), points=[(802, 605), (537, 605)], label_pos=0.15)
    d.edge(ai, px, "LLM · embedding", exit_=(0.62, 1), entry=(0.62, 0), label_pos=-0.2)
    d.edge(px, llm, "API", exit_=(1, 0.5), entry=(0, 0.55))
    d.save("hinh-4-x-topology", "Topology Conduit")


def architecture(icons: Path) -> None:
    d = Diagram(icons, 1400, 800)
    for y, h, label in ((20, 140, "Tầng giao diện"), (190, 250, "Tầng nghiệp vụ"), (470, 310, "Tầng dữ liệu và mô hình")):
        d.box(20, y, 1360, h, "#FAFCFB", "#94A3B8", dashed=True, arc=12)
        d.text(36, y + 8, 300, 24, label, 14, GRAY, True)

    fe = d.card(420, 50, 480, 90, "Frontend Portal", "nextdotjs", "#FFFFFF")
    d.text(436, 100, 450, 28, "Next.js 16 · React · Tailwind CSS (User, Creator, Admin)", 13, MUTED)

    be = d.card(180, 230, 600, 180, "Backend Gateway", "springboot")
    d.text(560, 242, 200, 26, "Spring Boot 3", 12, MUTED, False, "right")
    for i, (label, ic) in enumerate((
        ("Xác thực JWT, ABAC", "key"), ("Sàn agent, kiểm duyệt", "list-checks"),
        ("Ví credit, thanh toán", "wallet"), ("Chat và pipeline RAG", "message-square"),
    )):
        d.chip(198 + (i % 2) * 288, 286 + (i // 2) * 58, 276, 48, label, ic, size=14)

    ai = d.card(940, 230, 400, 180, "AI Service", "fastapi")
    d.text(1140, 242, 182, 26, "FastAPI", 12, MUTED, False, "right")
    for i, (label, ic) in enumerate((
        ("Chia đoạn", "scissors"), ("Embedding", "cpu"), ("Trích đồ thị", "git-branch"), ("Bộ nhớ", "brain"),
    )):
        d.chip(956 + (i % 2) * 186, 286 + (i // 2) * 58, 180, 48, label, ic)

    def store(x, y, w, icon, name, note):
        cid = d.box(x, y, w, 76, DATA_FILL, DATA_LINE)
        d.icon(x + 14, y + 22, icon, 30)
        d.text(x + 54, y + 8, w - 60, 60, f"<b>{name}</b><br>{note}", 13)
        return cid

    pg = store(50, 530, 300, "postgresql", "PostgreSQL + pgvector", "Nghiệp vụ và vector")
    rd = store(50, 640, 300, "redis", "Redis", "Phiên refresh token")
    s3 = store(380, 640, 260, "hard-drive", "SeaweedFS (S3)", "Tệp tải lên")
    nj = store(1080, 530, 260, "neo4j", "Neo4j", "Đồ thị tri thức")

    web = d.chip(380, 530, 260, 76, "Tavily (tìm kiếm web)", "globe", size=14, line=SOFT_LINE)
    px = d.card(680, 520, 370, 100, "Routing proxy", "route", CARD_FILL, TEAL)
    d.text(696, 566, 340, 40, "LiteLLM (đang dùng) · Bifrost, Portkey (thực nghiệm)", 13, MUTED)
    llm = d.box(680, 670, 660, 90, "#FFFFFF", SOFT_LINE)
    d.text(696, 678, 300, 24, "LLM Providers", 15, INK, True)
    for i, (label, ic) in enumerate((("OpenAI", "openai"), ("Anthropic", "anthropic"), ("Google Gemini", "googlegemini"))):
        d.chip(696 + i * 212, 708, 200, 40, label, ic)

    d.edge(fe, be, "REST · SSE · JWT", exit_=(0.125, 1), entry=(0.5, 0))
    d.edge(be, ai, "HTTP nội bộ", exit_=(1, 0.5), entry=(0, 0.5))
    d.edge(be, pg, "", exit_=(0.033, 1), entry=(0.5, 0))
    d.edge(be, rd, "", exit_=(0, 0.75), entry=(0, 0.5), points=[(34, 365), (34, 678)])
    d.edge(be, web, "Tìm web", PURPLE, exit_=(0.55, 1), entry=(0.5, 0))
    d.edge(be, s3, "Tệp", exit_=(0.8, 1), entry=(1, 0.5), points=[(660, 410), (660, 678)], label_pos=-0.35)
    d.edge(be, px, "Gọi LLM", exit_=(0.9, 1), entry=(0.108, 0), points=[(720, 470)], label_pos=0.3)
    d.edge(ai, px, "LLM · embedding", exit_=(0.15, 1), entry=(0.86, 0), points=[(1000, 470)], label_pos=-0.2)
    d.edge(ai, nj, "Đồ thị", exit_=(0.675, 1), entry=(0.5, 0), label_pos=0.1)
    d.edge(px, llm, "API", exit_=(0.5, 1), entry=(0.28, 0))
    d.save("hinh-4-6-kien-truc", "Hình 4.6")


def rag_pipeline(icons: Path) -> None:
    d = Diagram(icons, 1600, 820)
    d.box(20, 20, 1560, 300, "#FAFCFB", "#94A3B8", dashed=True, arc=12)
    d.icon(36, 34, "file-text", 26)
    d.text(70, 32, 700, 30, "Ingestion: khi Creator tải tài liệu lên", 18, INK, True)

    doc = d.card(50, 130, 190, 80, "Đọc tài liệu", "file-text", "#FFFFFF", title_size=15)
    d.text(66, 172, 160, 28, "PDF, TXT", 13, MUTED)
    ch = d.card(300, 90, 430, 160, "Chia đoạn (chunking)", "scissors")
    for i, label in enumerate(("auto", "fixed", "recursive", "structure", "semantic")):
        d.chip(316 + (i % 3) * 134, 142 + (i // 3) * 50, 126, 40, label)
    emb = d.card(810, 74, 300, 80, "Embedding", "cpu", title_size=15)
    d.text(826, 116, 270, 28, "text-embedding-3-small (1536)", 13, MUTED)
    ext = d.card(810, 206, 300, 80, "Trích thực thể, quan hệ", "git-branch", title_size=15)
    d.text(826, 248, 270, 28, "gpt-4o-mini", 13, MUTED)
    kho = d.box(1185, 60, 370, 240, "none", "#C3D3DD", dashed=True, arc=10)
    pg = d.card(1200, 74, 340, 80, "pgvector · kb_chunks", "postgresql", DATA_FILL, DATA_LINE, 15)
    d.text(1216, 116, 310, 28, "Index HNSW, lọc theo agent_id", 13, MUTED)
    nj = d.card(1200, 206, 340, 80, "Neo4j", "neo4j", DATA_FILL, DATA_LINE, 15)
    d.text(1216, 248, 310, 28, "Đồ thị, lọc theo agent_id", 13, MUTED)

    d.edge(doc, ch, exit_=(1, 0.5), entry=(0, 0.5))
    d.edge(ch, emb, "vector", exit_=(1, 0.15), entry=(0, 0.5), label_pos=-0.2)
    d.edge(ch, ext, "đồ thị", exit_=(1, 0.975), entry=(0, 0.5), label_pos=-0.2)
    d.edge(emb, pg, exit_=(1, 0.5), entry=(0, 0.5))
    d.edge(ext, nj, exit_=(1, 0.5), entry=(0, 0.5))

    d.box(20, 350, 1560, 450, "#FAFCFB", "#94A3B8", dashed=True, arc=12)
    d.icon(36, 364, "message-square", 26)
    d.text(70, 362, 900, 30, "Khi User chat: pipeline 8 module, Creator kéo thả và bật tắt", 18, INK, True)
    d.text(40, 764, 420, 24, "Viền nét đứt: module mặc định tắt", 13, GRAY)

    q = d.chip(40, 470, 120, 110, "<b>Câu hỏi</b>", None, fill=SOFT_FILL, line=SOFT_LINE, size=15)
    modules = [
        ("detect_language", "Đoán ngôn ngữ", "globe", True),
        ("rewrite_query", "Viết lại câu hỏi", "search", True),
        ("recall_memory", "Nhớ về người dùng", "brain", True),
        ("retrieve", "Truy hồi top_k", "database", False),
        ("filter_relevance", "Cổng liên quan", "shield-check", False),
        ("build_context", "Dựng ngữ cảnh", "layers", False),
        ("web_search", "Đề nghị tìm web", "globe", False),
        ("call_llm", "Gọi mô hình", "zap", False),
    ]
    prev = q
    ids = {}
    for i, (code, label, ic, off) in enumerate(modules):
        x = 190 + i * 158
        cid = d.box(x, 470, 140, 110, CARD_FILL if not off else "#FFFFFF", TEAL if not off else GRAY, off)
        d.icon(x + 58, 480, ic, 24)
        d.text(x + 4, 510, 132, 26, f"<b>{i + 1}. {label}</b>", 12, INK, False, "center")
        d.text(x + 4, 540, 132, 24, code, 12, MUTED, False, "center")
        d.edge(prev, cid, exit_=(1, 0.5), entry=(0, 0.5), width=1.5)
        prev = ids[code] = cid

    ans = d.chip(1456, 470, 110, 110, "<b>Câu trả lời<br>và nguồn</b>", None, fill="#FFF3E6", line="#F0B27A", size=14)
    d.edge(prev, ans, exit_=(1, 0.5), entry=(0, 0.5), width=1.5)

    d.edge(kho, ids["retrieve"], "truy hồi từ kho của agent (vector, đồ thị hoặc lai)", GRAY, True,
           exit_=(0.5, 1), entry=(0.5, 0), points=[(1370, 420), (734, 420)])

    ref = d.card(990, 670, 420, 110, "Không đủ bằng chứng", "shield-check", SOFT_FILL, SOFT_LINE, 15, PURPLE)
    d.text(1006, 712, 392, 60, "Câu từ chối, tối đa 2 câu hỏi gợi ý<br>và nút “Tìm trên web”; không hiển thị nguồn", 13, INK)
    tav = d.card(520, 685, 330, 80, "Tavily", "globe", "#FFFFFF", SOFT_LINE, 15)
    d.text(536, 727, 300, 28, "Trả lời kèm nguồn trang web", 13, MUTED)
    d.edge(ans, ref, "STATUS: INSUFFICIENT_EVIDENCE", PURPLE, exit_=(0.5, 1), entry=(1, 0.5),
           points=[(1511, 725)], label_pos=-0.6, label_dx=-70)
    d.edge(ref, tav, "Đồng ý", PURPLE, exit_=(0, 0.5), entry=(1, 0.5))
    d.save("hinh-4-11-pipeline-rag", "Hình 4.11")


def main() -> None:
    icons = Path(sys.argv[1])
    topology(icons)
    architecture(icons)
    rag_pipeline(icons)
    print("saved", OUT)


if __name__ == "__main__":
    main()
