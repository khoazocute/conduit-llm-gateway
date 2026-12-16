"""Sinh ban dau cho cac so do draw.io phan cua Hung: Hinh 3.2, 3.3, 4.1-4.3, 4.5, 4.6 (topology), 4.11, 4.13, 5.1.

Chay: python experiments/analysis/make_drawio.py <node_modules co simple-icons va lucide-static> [ten file ...]
Co chu 20px tren khung rong 900-1150px: chen vao trang A4 (rong 451pt) van doc duoc.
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

    def box(self, x, y, w, h, fill=CARD_FILL, line=CARD_LINE, dashed=False, value="", size=20,
            color=INK, bold=False, arc=8, valign="middle", align="center") -> str:
        style = (
            f"rounded=1;absoluteArcSize=1;arcSize={arc * 2};whiteSpace=wrap;html=1;fillColor={fill};"
            f"strokeColor={line};fontFamily={FONT};fontSize={size};fontColor={color};fontStyle={1 if bold else 0};"
            f"verticalAlign={valign};align={align};spacing=6;"
        )
        if dashed:
            style += "dashed=1;dashPattern=6 4;"
        return self.vertex(x, y, w, h, style, value)

    def text(self, x, y, w, h, value, size=20, color=INK, bold=False, align="left") -> str:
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
             title_size=22, title_color=INK) -> str:
        cid = self.box(x, y, w, h, fill, line)
        tx = x + 16
        if icon:
            self.icon(x + 16, y + 14, icon, 30)
            tx = x + 56
        self.text(tx, y + 12, w - (tx - x) - 8, 34, title, title_size, title_color, True)
        return cid

    def chip(self, x, y, w, h, label: str, icon: str | None = None, dashed=False, size=20,
             fill=CHIP_FILL, line=CHIP_LINE, color=INK) -> str:
        cid = self.box(x, y, w, h, fill, line, dashed, arc=6)
        tx = x + 8
        if icon:
            self.icon(x + 10, y + (h - 24) / 2, icon, 24)
            tx = x + 42
        self.text(tx, y, w - (tx - x) - 6, h, label, size, color, False, "left" if icon else "center")
        return cid

    def edge(self, src, dst, label="", color=TEAL, dashed=False, exit_=None, entry=None, points=(),
             label_pos=0.0, label_dx=0, label_dy=0, width=1.8, arrow=True) -> None:
        style = (
            f"edgeStyle=orthogonalEdgeStyle;rounded=1;arcSize=8;html=1;strokeColor={color};strokeWidth={width};"
            f"fontFamily={FONT};fontSize=18;fontStyle=1;fontColor={color};endArrow=block;endFill=1;endSize=6;"
            f"labelBackgroundColor=#FFFFFF;jumpStyle=arc;"
        )
        if dashed:
            style += "dashed=1;dashPattern=6 4;"
        if not arrow:
            style += "endArrow=none;"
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


def node(d, x, y, w, h, title, note="", icon=None, fill=CARD_FILL, line=CARD_LINE, dashed=False, color=INK) -> str:
    """Khoi co icon, tieu de dam va dong ghi chu; chu nam tren khoi de de sua trong draw.io."""
    cid = d.box(x, y, w, h, fill, line, dashed)
    tx = x + 14
    if icon:
        d.icon(x + 14, y + (h - 32) / 2, icon, 32)
        tx = x + 56
    value = f"<b>{title}</b>" + (f'<br><span style="color:{MUTED};font-size:18px">{note}</span>' if note else "")
    d.text(tx, y, w - (tx - x) - 10, h, value, 20, color)
    return cid


def group(d, x, y, w, h, title="", icon=None) -> str:
    cid = d.box(x, y, w, h, "#FAFCFB", "#94A3B8", dashed=True, arc=12)
    if title:
        tx = x + 16
        if icon:
            d.icon(x + 14, y + 12, icon, 28)
            tx = x + 50
        d.text(tx, y + 10, w - (tx - x) - 8, 32, title, 22, INK, True)
    return cid


DOWN = dict(exit_=(0.5, 1), entry=(0.5, 0))
RIGHT = dict(exit_=(1, 0.5), entry=(0, 0.5))


def topology(icons: Path) -> None:
    d = Diagram(icons, 1200, 1340)
    fe = d.card(20, 130, 660, 112, "Frontend Portal", "nextdotjs", "#FFFFFF")
    d.text(36, 190, 630, 34, "Next.js · React · Tailwind CSS", 20, MUTED)
    for label, ic, x in (("User", "user", 30), ("Creator", "user-cog", 250), ("Admin", "shield-check", 470)):
        actor = d.chip(x, 20, 200, 56, f"<b>{label}</b>", ic, fill=SOFT_FILL, line=SOFT_LINE, size=22)
        d.edge(actor, fe, color=GRAY, exit_=(0.5, 1), entry=(round((x + 80) / 660, 3), 0))
    pay = node(d, 800, 110, 380, 90, "Mock Payment", "cổng thanh toán giả lập", "credit-card", "#FFFFFF", SOFT_LINE)
    web = node(d, 800, 230, 380, 90, "Tavily", "tìm kiếm web", "globe", "#FFFFFF", SOFT_LINE)

    be = d.card(20, 370, 660, 300, "Backend Gateway", "springboot")
    d.text(420, 382, 244, 34, "Spring Boot 3", 18, MUTED, False, "right")
    for i, (label, ic) in enumerate((
        ("JWT + ABAC", "key"), ("Sàn agent, duyệt", "list-checks"),
        ("Ví credit, tính phí", "wallet"), ("Webhook HMAC", "webhook"),
        ("Chat SSE", "message-square"), ("Pipeline RAG", "layers"),
    )):
        d.chip(36 + (i % 2) * 320, 436 + (i // 2) * 74, 308, 62, label, ic)

    ai = d.card(800, 370, 380, 300, "AI Service", "fastapi")
    d.text(1010, 382, 154, 34, "FastAPI", 18, MUTED, False, "right")
    for i, (label, ic) in enumerate((
        ("Chia đoạn, embedding", "scissors"), ("Trích đồ thị", "git-branch"),
        ("Phân tích câu hỏi", "search"), ("Bộ nhớ, gợi ý câu hỏi", "brain"),
    )):
        d.chip(816, 430 + i * 58, 348, 50, label, ic)

    group(d, 20, 750, 1160, 560, "Hạ tầng chạy bằng Docker Compose", "docker")
    data = d.card(40, 810, 520, 480, "Lớp dữ liệu", "database", DATA_FILL, DATA_LINE)
    stores = [
        ("PostgreSQL + pgvector", "nghiệp vụ và vector", "postgresql"), ("Neo4j", "đồ thị tri thức", "neo4j"),
        ("Redis", "phiên refresh token", "redis"), ("SeaweedFS (S3)", "tệp tải lên", "hard-drive"),
    ]
    ids = [node(d, 60, 872 + i * 103, 480, 90, name, note, ic, "#FFFFFF", DATA_LINE)
           for i, (name, note, ic) in enumerate(stores)]

    px = d.card(640, 810, 520, 270, "Routing proxy", "route")
    node(d, 660, 868, 480, 96, "LiteLLM (đang dùng)", "theo chi phí, có fallbacks", "zap", "#FFFFFF", TEAL)
    node(d, 660, 978, 232, 84, "Bifrost", "thí nghiệm", None, "#FFFFFF", GRAY, True)
    node(d, 908, 978, 232, 84, "Portkey", "thí nghiệm", None, "#FFFFFF", GRAY, True)

    llm = d.card(640, 1150, 520, 140, "LLM APIs", "globe", "#FFFFFF", SOFT_LINE)
    for i, (label, ic) in enumerate((("OpenAI", "openai"), ("Anthropic", "anthropic"), ("Gemini", "googlegemini"))):
        d.chip(654 + i * 166, 1214, 160, 54, label, ic, size=18)

    d.edge(fe, be, "REST · SSE · JWT", exit_=(0.333, 1), entry=(0.333, 0))
    d.edge(pay, be, "Webhook HMAC", PURPLE, exit_=(0, 0.5), entry=(0.94, 0),
           points=[(765, 155), (765, 340), (640, 340)], label_pos=0.62, label_dy=-2)
    d.edge(be, web, "Tìm web", PURPLE, exit_=(0.74, 0), entry=(0, 0.5), points=[(508, 275)], label_pos=0.4)
    d.edge(be, ai, "HTTP", **RIGHT)
    d.edge(be, data, "Đọc / ghi", exit_=(0.394, 1), entry=(0.5, 0), label_pos=-0.4)
    d.edge(be, px, "Gọi LLM", exit_=(0.85, 1), entry=(0.2, 0), points=[(581, 725), (744, 725)])
    d.edge(ai, px, "LLM · embedding", exit_=(0.65, 1), entry=(0.78, 0), points=[(1047, 725), (1046, 725)], label_pos=-0.35)
    d.edge(ai, ids[1], "đồ thị", exit_=(0.1, 1), entry=(1, 0.5), points=[(838, 695), (600, 695), (600, 1020)],
           label_pos=0.3)
    d.edge(px, llm, "API", **DOWN)
    d.save("hinh-4-x-topology", "Topology Conduit")


def rag_pipeline(icons: Path) -> None:
    d = Diagram(icons, 1000, 1250)
    group(d, 10, 10, 980, 470, "Khi Creator tải tài liệu lên", "file-text")
    doc = node(d, 30, 70, 260, 90, "Đọc tài liệu", "PDF, TXT", "file-text", "#FFFFFF")
    ch = d.card(350, 66, 620, 160, "Chia đoạn (chunking)", "scissors")
    for i, label in enumerate(("auto", "fixed", "recursive", "structure", "semantic")):
        d.chip(366 + (i % 3) * 198, 122 + (i // 3) * 50, 188, 42, label)
    emb = node(d, 30, 270, 440, 80, "Embedding", "text-embedding-3-small", "cpu")
    ext = node(d, 530, 270, 440, 80, "Trích thực thể, quan hệ", "gpt-4o-mini", "git-branch")
    pg = node(d, 30, 380, 440, 80, "pgvector (HNSW)", "lọc theo agent_id", "postgresql", DATA_FILL, DATA_LINE)
    nj = node(d, 530, 380, 440, 80, "Neo4j", "lọc theo agent_id", "neo4j", DATA_FILL, DATA_LINE)
    d.edge(doc, ch, **RIGHT)
    d.edge(ch, emb, "vector", exit_=(0.1, 1), entry=(0.5, 0), points=[(412, 248), (250, 248)])
    d.edge(ch, ext, "đồ thị", exit_=(0.645, 1), entry=(0.5, 0))
    d.edge(emb, pg, **DOWN)
    d.edge(ext, nj, **DOWN)

    group(d, 10, 500, 980, 740, "Khi User chat: pipeline 8 module", "message-square")
    d.text(520, 512, 450, 32, "nét đứt: module mặc định tắt", 18, GRAY, False, "right")
    modules = [
        ("Đoán ngôn ngữ", "detect_language", "globe", True), ("Viết lại câu hỏi", "rewrite_query", "search", True),
        ("Nhớ về người dùng", "recall_memory", "brain", True), ("Truy hồi top_k", "retrieve: pgvector, Neo4j", "database", False),
        ("Cổng liên quan", "filter_relevance", "shield-check", False), ("Dựng ngữ cảnh", "build_context", "layers", False),
        ("Đề nghị tìm web", "web_search", "globe", False), ("Gọi mô hình", "call_llm", "zap", False),
    ]
    q = d.box(30, 566, 400, 56, SOFT_FILL, SOFT_LINE, value="<b>Câu hỏi</b>")
    ids, prev = [], q
    for i, (label, code, ic, off) in enumerate(modules):
        col, row = i // 4, i % 4
        x, y = 30 + col * 540, 652 + row * 112
        cid = node(d, x, y, 400, 82, f"{i + 1}. {label}", code, ic, "#FFFFFF" if off else CARD_FILL, GRAY if off else TEAL, off)
        if i == 4:
            d.edge(prev, cid, exit_=(1, 0.5), entry=(0, 0.5), points=[(500, 1029), (500, 693)])
        else:
            d.edge(prev, cid, **DOWN)
        prev = cid
        ids.append(cid)
    ans = d.box(570, 1094, 400, 56, "#FFF3E6", "#F0B27A", value="<b>Câu trả lời và nguồn</b>")
    d.edge(prev, ans, **DOWN)
    ref = node(d, 30, 1094, 400, 130, "Không đủ bằng chứng", "câu từ chối, tối đa 2 câu gợi ý,<br>nút “Tìm trên web”",
               "shield-check", SOFT_FILL, SOFT_LINE, False, PURPLE)
    tav = node(d, 570, 1170, 400, 56, "Tavily: trả lời từ web", "", "globe", "#FFFFFF", SOFT_LINE)
    d.edge(ans, ref, "thiếu", PURPLE, exit_=(0, 0.5), entry=(1, 0.215))
    d.edge(ref, tav, "đồng ý", PURPLE, exit_=(1, 0.8), entry=(0, 0.5))
    d.save("hinh-4-11-pipeline-rag", "Hình 4.11")


def evaluation_process(icons: Path) -> None:
    d = Diagram(icons, 900, 620)
    steps = [
        ("Giả thuyết nghiên cứu", "H1-H3, RQ1, RQ2; ghi ngày 14/10/2026, trước khi chạy", "list-checks", CARD_FILL, CARD_LINE),
        ("Thực nghiệm có kiểm soát", "80 câu × 3 proxy × 3 lần = 720 lượt", "zap", CARD_FILL, CARD_LINE),
        ("Quy tắc quyết định bốn bước", "khóa trước, ngày 11/09/2026", "key", SOFT_FILL, SOFT_LINE),
        ("Kết luận định lượng", "chọn proxy tích hợp", "shield-check", "#FFF3E6", "#F0B27A"),
    ]
    prev = None
    for i, (title, note, ic, fill, line) in enumerate(steps):
        cid = node(d, 100, 20 + i * 155, 700, 100, f"{i + 1}. {title}", note, ic, fill, line)
        if prev:
            d.edge(prev, cid, **DOWN)
        prev = cid
    d.save("hinh-3-2-quy-trinh-danh-gia", "Hình 3.2")


def decision_rule(icons: Path) -> None:
    d = Diagram(icons, 900, 1100)

    def q(x, y, w, h, value):
        return d.vertex(x, y, w, h, f"rhombus;whiteSpace=wrap;html=1;fillColor={SOFT_FILL};strokeColor={PURPLE};"
                        f"fontFamily={FONT};fontSize=20;fontColor={INK};", value)

    def b(x, y, w, h, value, fill=CARD_FILL, line=CARD_LINE, arc=8):
        return d.box(x, y, w, h, fill, line, value=value, arc=arc)

    start = b(150, 10, 300, 56, "<b>Bắt đầu: từng proxy</b>", SOFT_FILL, SOFT_LINE, 28)
    q1 = q(110, 110, 380, 160, "Bước 1: tỷ lệ đạt<br>gộp 4 bộ đề &lt; 80%?")
    out = b(620, 155, 260, 70, "<b>Loại proxy</b>", "#FDECEC", "#E59A9A")
    c2 = b(110, 330, 380, 90, "<b>Bước 2:</b> so chi phí trung bình<br>mỗi câu hỏi")
    q2 = q(110, 480, 380, 160, "Bước 3: chênh<br>chi phí &lt; 5%?")
    r1 = b(620, 525, 260, 70, "Chọn proxy<br><b>rẻ nhất</b>", "#E7F6EC", "#8CC9A0")
    q3 = q(110, 700, 380, 160, "p95 latency<br>khác nhau?")
    r2 = b(620, 745, 260, 70, "Chọn proxy có<br><b>p95 thấp hơn</b>", "#E7F6EC", "#8CC9A0")
    r3 = b(110, 930, 380, 90, "<b>Bước 4:</b> chọn proxy có<br>consistency cao hơn", "#E7F6EC", "#8CC9A0")
    dp = b(620, 300, 260, 150, "Loại hết (D13):<br>chọn chi phí trên<br>mỗi câu đạt<br>thấp nhất", "#FFF3E6", "#F0B27A")
    d.edge(start, q1, **DOWN)
    d.edge(q1, out, "Đúng", **RIGHT)
    d.edge(q1, c2, "Sai", **DOWN)
    d.edge(c2, q2, **DOWN)
    d.edge(q2, r1, "Không", **RIGHT)
    d.edge(q2, q3, "Có", **DOWN)
    d.edge(q3, r2, "Có", **RIGHT)
    d.edge(q3, r3, "Vẫn hòa", **DOWN)
    d.edge(out, dp, "nếu loại hết", GRAY, True, **DOWN)
    d.save("hinh-3-3-quy-tac-quyet-dinh", "Hình 3.3")


def use_case(icons: Path) -> None:
    d = Diagram(icons, 960, 800)

    def uc(x, y, value, dashed=False):
        style = (f"ellipse;whiteSpace=wrap;html=1;fillColor={'#FFFFFF' if dashed else CARD_FILL};"
                 f"strokeColor={GRAY if dashed else TEAL};fontFamily={FONT};fontSize=20;fontColor={INK};")
        return d.vertex(x, y, 270, 84, style + ("dashed=1;" if dashed else ""), value)

    columns = [
        ("Admin", "shield-check", [("Quản lý API key<br>và bảng giá", False), ("Duyệt hoặc<br>từ chối agent", False),
                                   ("Quản lý<br>người dùng", False)]),
        ("Creator", "user-cog", [("Tạo, sửa,<br>gửi duyệt agent", False), ("Quản lý cơ sở<br>tri thức (RAG)", False),
                                 ("Theo dõi<br>doanh thu", True)]),
        ("User", "user", [("Duyệt sàn,<br>mua agent", False), ("Chat với agent", False), ("Quản lý<br>ví credit", False)]),
    ]
    login = None
    heads = []
    for c, (actor, ic, cases) in enumerate(columns):
        x = 30 + c * 315
        head = d.chip(x + 40, 20, 190, 60, f"<b>{actor}</b>", ic, fill=SOFT_FILL, line=SOFT_LINE, size=22)
        heads.append(head)
        for i, (value, dashed) in enumerate(cases):
            cid = uc(x, 140 + i * 135, value, dashed)
            d.edge(head, cid, color=GRAY, exit_=(0, 0.5), entry=(0, 0.5), points=[(x - 14, 50), (x - 14, 182 + i * 135)], width=1.4, arrow=False)
    login = uc(345, 580, "Đăng ký,<br>đăng nhập")
    d.edge(heads[0], login, color=GRAY, exit_=(1, 0.5), entry=(0, 0.5), points=[(312, 50), (312, 622)], width=1.4, arrow=False)
    d.edge(heads[2], login, color=GRAY, exit_=(1, 0.5), entry=(1, 0.5), points=[(948, 50), (948, 622)], width=1.4, arrow=False)
    d.edge(heads[1], login, color=GRAY, exit_=(1, 0.5), entry=(0.5, 0), points=[(627, 50), (627, 545), (480, 545)], width=1.4,
           arrow=False)
    d.text(30, 710, 900, 34, "Nét đứt: có trong thiết kế, chưa hiện thực", 18, GRAY, False, "center")
    d.save("hinh-4-1-use-case", "Hình 4.1")


def admin_functions(icons: Path) -> None:
    d = Diagram(icons, 900, 600)
    root = node(d, 300, 20, 300, 76, "Admin", "quản trị hệ thống", "shield-check", SOFT_FILL, SOFT_LINE)
    items = [
        ("API key thượng nguồn", "mã hóa AES-GCM", "key", False), ("Bảng giá model", "đơn giá, hệ số markup", "wallet", False),
        ("Duyệt agent", "duyệt hoặc từ chối", "list-checks", False), ("Quản lý người dùng", "tìm, khóa, mở khóa", "user-cog", False),
        ("Chi phí và doanh thu", "báo cáo", "database", True), ("Giám sát định tuyến", "model, chi phí, fallback", "route", True),
    ]
    for i, (title, note, ic, off) in enumerate(items):
        col, row = i % 2, i // 2
        x, y = 40 + col * 450, 150 + row * 130
        cid = node(d, x, y, 370, 96, title, note, ic, "#FFFFFF" if off else CARD_FILL, GRAY if off else CARD_LINE, off)
        d.edge(root, cid, color=GRAY, exit_=(0.5, 1), entry=(1, 0.5) if col == 0 else (0, 0.5), points=[(450, y + 48)])
    d.text(40, 540, 820, 34, "Nét đứt: chưa hiện thực", 18, GRAY, False, "center")
    d.save("hinh-4-2-chuc-nang-admin", "Hình 4.2")


def creator_functions(icons: Path) -> None:
    d = Diagram(icons, 1000, 900)
    root = node(d, 20, 20, 330, 76, "Creator", "người tạo agent", "user-cog", SOFT_FILL, SOFT_LINE)
    items = [
        ("Tạo agent", "tên, giới thiệu, chỉ dẫn riêng", "Agent draft", False),
        ("Quản lý cơ sở tri thức", "tải, xóa tài liệu; chunking, index, pipeline", "Kho tri thức", False),
        ("Thử agent", "chat thử, không trừ credit", "Kết quả thử", True),
        ("Đặt giá và gửi duyệt", "giá VND, credit tặng kèm", "Agent pending", False),
        ("Quản lý agent đã xuất bản", "sửa, gỡ xuất bản, gửi duyệt lại", "Agent cập nhật", False),
        ("Theo dõi doanh thu", "lượt mua, doanh thu", "Báo cáo", True),
    ]
    for i, (title, note, result, off) in enumerate(items):
        y = 130 + i * 122
        fill, line = ("#FFFFFF", GRAY) if off else (CARD_FILL, CARD_LINE)
        cid = node(d, 90, y, 620, 96, f"{i + 1}. {title}", note, None, fill, line, off)
        res = d.box(780, y + 16, 200, 64, "#FFFFFF" if off else "#FFF3E6", GRAY if off else "#F0B27A", off, value=result)
        d.edge(root, cid, color=GRAY, exit_=(0.12, 1), entry=(0, 0.5), points=[(60, y + 48)])
        d.edge(cid, res, color=GRAY, **RIGHT)
    d.text(90, 862, 890, 34, "Nét đứt: chưa hiện thực", 18, GRAY, False, "center")
    d.save("hinh-4-3-chuc-nang-creator", "Hình 4.3")


def modules_overview(icons: Path) -> None:
    d = Diagram(icons, 900, 640)
    g = node(d, 260, 250, 380, 100, "LLM Gateway", "trục trung tâm", "route", CARD_FILL, TEAL)
    mk = node(d, 20, 40, 380, 90, "Sàn agent", "marketplace", "list-checks", "#FFFFFF")
    nc = node(d, 500, 40, 380, 90, "Tạo agent", "no-code", "user-cog", "#FFFFFF")
    rag = node(d, 20, 470, 270, 90, "RAG", "cấu hình được", "layers", "#FFFFFF")
    pay = node(d, 315, 470, 300, 90, "Ví và thanh toán", "credit", "wallet", "#FFFFFF")
    adm = node(d, 640, 470, 240, 90, "Quản trị", "Admin", "shield-check", "#FFFFFF")
    d.edge(g, mk, color=GRAY, exit_=(0.2, 0), entry=(0.5, 1))
    d.edge(g, nc, color=GRAY, exit_=(0.8, 0), entry=(0.5, 1))
    d.edge(g, rag, color=GRAY, exit_=(0, 0.5), entry=(0.5, 0))
    d.edge(g, pay, color=GRAY, exit_=(0.54, 1), entry=(0.5, 0))
    d.edge(g, adm, color=GRAY, exit_=(1, 0.5), entry=(0.5, 0))
    d.box(20, 580, 860, 50, SOFT_FILL, SOFT_LINE, value="Bảo mật xuyên suốt: JWT, ABAC, AES-GCM, chữ ký webhook", color=PURPLE)
    d.save("hinh-4-5-module", "Hình 4.5")


def sitemap(icons: Path) -> None:
    d = Diagram(icons, 940, 760)

    def pages(x, y, title, ic, items):
        d.card(x, y, 440, 70 + len(items) * 62, title, ic)
        for i, (route, note) in enumerate(items):
            d.chip(x + 14, y + 62 + i * 62, 412, 52, f'<b>{note}</b> <span style="color:{MUTED};font-size:16px">{route}</span>')

    pages(20, 20, "Công khai và chung", "globe", [("/", "Sàn agent"), ("/login", "Đăng nhập"), ("/register", "Đăng ký")])
    pages(480, 20, "User", "user", [("/agents/[id]", "Chi tiết agent"), ("/agents/[id]/chat", "Chat"),
                                     ("/library", "Đã mua"), ("/wallet", "Ví credit")])
    pages(20, 380, "Creator", "user-cog", [("/dashboard", "Bảng điều khiển"), ("/dashboard/agents/new", "Tạo agent"),
                                           ("/dashboard/agents/[id]/edit", "Sửa agent")])
    pages(480, 380, "Admin", "shield-check", [("/admin/agents", "Duyệt agent"), ("/admin/users", "Người dùng"),
                                              ("/admin/api-keys", "API key"), ("/admin/model-pricing", "Bảng giá")])
    d.save("hinh-4-13-so-do-trang", "Hình 4.13")


def deployment(icons: Path) -> None:
    d = Diagram(icons, 1000, 1000)
    group(d, 10, 10, 720, 980, "Laptop phát triển")
    br = node(d, 180, 70, 380, 80, "Trình duyệt", "User, Creator, Admin", "user", SOFT_FILL, SOFT_LINE)
    fe = node(d, 180, 200, 380, 80, "Frontend", "Next.js, cổng 3000", "nextdotjs", "#FFFFFF")
    be = node(d, 40, 350, 290, 90, "Backend", "Spring Boot", "springboot")
    ai = node(d, 420, 350, 290, 90, "AI Service", "FastAPI, cổng 8000", "fastapi")
    dk = group(d, 30, 500, 680, 470, "Docker Desktop: 8 container", "docker")
    boxes = [
        ("LiteLLM", "4000", "zap"), ("Bifrost", "8080", "arrow-right-left"),
        ("Portkey", "8787", "arrow-right-left"), ("PostgreSQL + pgvector", "5432", "postgresql"),
        ("Redis", "26379", "redis"), ("Neo4j", "7687", "neo4j"),
        ("SeaweedFS", "8333", "hard-drive"), ("pgAdmin", "5050", "database"),
    ]
    for i, (name, port, ic) in enumerate(boxes):
        node(d, 46 + (i % 2) * 330, 560 + (i // 2) * 100, 318, 82, name, f"cổng {port}", ic, "#FFFFFF")
    llm = d.card(770, 350, 220, 250, "Internet", "globe", "#FFFFFF", SOFT_LINE)
    for i, (label, ic) in enumerate((("OpenAI", "openai"), ("Anthropic", "anthropic"), ("Gemini", "googlegemini"))):
        d.chip(782, 410 + i * 60, 196, 52, label, ic)
    d.edge(br, fe, "HTTP", **DOWN)
    d.edge(fe, be, "REST · SSE", exit_=(0.1, 1), entry=(0.63, 0))
    d.edge(be, ai, "HTTP", **RIGHT)
    d.edge(be, dk, exit_=(0.5, 1), entry=(0.228, 0))
    d.edge(ai, dk, exit_=(0.5, 1), entry=(0.787, 0))
    d.edge(dk, llm, "API", exit_=(1, 0.1), entry=(0, 0.788))
    d.save("hinh-5-1-trien-khai", "Hình 5.1")


FIGURES = {
    "topology": topology, "pipeline": rag_pipeline, "3.2": evaluation_process, "3.3": decision_rule, "4.1": use_case,
    "4.2": admin_functions, "4.3": creator_functions, "4.5": modules_overview, "4.13": sitemap, "5.1": deployment,
}


def main() -> None:
    icons = Path(sys.argv[1])
    for name in sys.argv[2:] or FIGURES:
        FIGURES[name](icons)
    print("saved", OUT)


if __name__ == "__main__":
    main()
