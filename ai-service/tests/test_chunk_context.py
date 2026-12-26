"""K2b: tiền tố metadata (tên tài liệu + các cấp tiêu đề) cho embedding và BM25. Không gọi mạng."""

import os
import unittest
from unittest import mock

from fastapi.testclient import TestClient

import main
from chunk_context import (
    ELLIPSIS, PREFIX_MAX_CHARS, chunk_prefix, document_title, index_text, title_from_filename,
)
from chunking import chunk_structure, normalize
from ingest import EMBEDDING_DIMENSIONS

TOKEN = "test-token"

LAW = (
    "LUẬT ĐẤT ĐAI\n\n"
    "Chương I\nQUY ĐỊNH CHUNG\n\n"
    "Điều 1. Phạm vi điều chỉnh\n" + "Luật này quy định về chế độ sở hữu đất đai. " * 12 + "\n\n"
    "Điều 2. Đối tượng áp dụng\n" + "Cơ quan nhà nước thực hiện quyền hạn và trách nhiệm. " * 12 + "\n\n"
    "Chương II\nQUYỀN CỦA NHÀ NƯỚC\n\n"
    "Điều 12. Những hành vi bị nghiêm cấm\n" + "Lấn đất, chiếm đất, hủy hoại đất. " * 12 + "\n"
)


class TitleTest(unittest.TestCase):
    def test_filename_title_needs_letters_and_is_not_an_id(self):
        self.assertEqual(title_from_filename("Adam_Worth.txt"), "Adam Worth")
        self.assertEqual(title_from_filename("agents/x/Lê Lợi.txt"), "Lê Lợi")
        self.assertEqual(title_from_filename("C:\\docs\\Luat Dat dai.pdf"), "Luat Dat dai")
        self.assertIsNone(title_from_filename("1601.02403.txt"))  # mã arXiv
        self.assertIsNone(title_from_filename("3f2b1c4e-9ebf-4284-a527-85848d378ce9.pdf"))
        self.assertIsNone(title_from_filename(None))

    def test_markdown_level_one_title_wins_over_the_filename(self):
        text = normalize("\n# Argumentation Mining\n\n## Abstract\nBody.")
        self.assertEqual(document_title("1601.02403.txt", text), "Argumentation Mining")
        # Tiêu đề cấp 2 ở dòng đầu không phải tên tài liệu -> dùng tên file.
        self.assertEqual(document_title("Adele.txt", normalize("## Early life\nBody.")), "Adele")
        self.assertIsNone(document_title("1601.02403.txt", normalize("Plain text without a title.")))


class PrefixTest(unittest.TestCase):
    def test_title_equal_to_the_first_heading_is_not_repeated(self):
        self.assertEqual(chunk_prefix("Argumentation Mining", ["Argumentation Mining", "Abstract"]),
                         "Argumentation Mining > Abstract")

    def test_missing_title_or_headings(self):
        self.assertEqual(chunk_prefix(None, ["Chương I", "Điều 1. Phạm vi"]), "Chương I > Điều 1. Phạm vi")
        self.assertEqual(chunk_prefix("Adele", []), "Adele")
        self.assertEqual(chunk_prefix("Adele", None), "Adele")
        self.assertIsNone(chunk_prefix(None, []))
        self.assertIsNone(chunk_prefix("", ["  "]))

    def test_long_prefix_keeps_title_and_last_heading(self):
        path = ["Phần " + "x" * 150, "Chương " + "y" * 150, "Điều 9. Bồi thường"]
        prefix = chunk_prefix("Luật Đất đai", path)
        self.assertLessEqual(len(prefix), PREFIX_MAX_CHARS)
        self.assertEqual(prefix, f"Luật Đất đai > {ELLIPSIS} > Điều 9. Bồi thường")
        self.assertLessEqual(len(chunk_prefix("T" * 500, [])), PREFIX_MAX_CHARS)

    def test_index_text_keeps_the_original_text_after_the_prefix(self):
        self.assertEqual(index_text("A > B", "nội dung"), "A > B\n\nnội dung")
        self.assertEqual(index_text(None, "nội dung"), "nội dung")


class StructureMetadataTest(unittest.TestCase):
    def test_legal_chunks_carry_chapter_and_article_and_offsets_stay_on_the_original_text(self):
        text = normalize(LAW)
        chunks = chunk_structure(text, size=500, min_size=200)
        prefixes = [chunk_prefix(document_title("Luật Đất đai 2024.txt", text), c.metadata["heading_path"])
                    for c in chunks]
        for c in chunks:
            self.assertEqual(text[c.start_char:c.end_char], c.text)  # trích dẫn, vị trí không đổi
            self.assertNotIn(" > ", c.text)
        art12 = [p for c, p in zip(chunks, prefixes) if "Lấn đất" in c.text]
        self.assertTrue(art12)
        self.assertTrue(all(p == "Luật Đất đai 2024 > Chương II. QUYỀN CỦA NHÀ NƯỚC > Điều 12. Những hành vi bị nghiêm cấm"
                            for p in art12), art12)
        # Phần mở đầu trước "Chương I" không có tiêu đề -> chỉ còn tên tài liệu.
        self.assertEqual(prefixes[0].split(" > ")[0], "Luật Đất đai 2024")

    def test_chapter_name_on_the_next_line_joins_the_chapter_heading(self):
        # K4: "Chương II" rồi dòng tên IN HOA -> một tiêu đề; dòng thường hay đầu mục kế tiếp thì không gộp.
        text = normalize(LAW)
        chunks = chunk_structure(text, size=500, min_size=200)
        paths = [c.metadata["heading_path"] for c in chunks]
        self.assertIn(["Chương I. QUY ĐỊNH CHUNG", "Điều 1. Phạm vi điều chỉnh"], paths)
        self.assertIn(["Chương II. QUYỀN CỦA NHÀ NƯỚC", "Điều 12. Những hành vi bị nghiêm cấm"], paths)
        for c in chunks:
            self.assertEqual(text[c.start_char:c.end_char], c.text)
        other = normalize("Chương III\nĐiều 20. Giá đất\n" + "Giá đất do Nhà nước quy định. " * 10
                          + "\n\nChương IV\nmột dòng chữ thường\n" + "Nội dung. " * 30)
        paths = [c.metadata["heading_path"] for c in chunk_structure(other, size=500, min_size=100)]
        self.assertIn(["Chương III", "Điều 20. Giá đất"], paths)
        self.assertIn(["Chương IV"], paths)

    def test_chapter_name_wrapped_over_two_lines_is_joined(self):
        # Luật Đất đai 2026: tên chương dài xuống dòng ("... QUẢN LÝ" / "VÀ KHAI THÁC QUỸ ĐẤT").
        text = normalize("Chương V\nTHU HỒI ĐẤT, TRƯNG DỤNG ĐẤT; PHÁT TRIỂN, QUẢN LÝ \nVÀ KHAI THÁC QUỸ ĐẤT\n"
                         "Điều 78. Thu hồi đất vì mục đích quốc phòng, an ninh\n" + "Nhà nước thu hồi đất. " * 20)
        chunks = chunk_structure(text, size=500, min_size=100)
        title = "Chương V. THU HỒI ĐẤT, TRƯNG DỤNG ĐẤT; PHÁT TRIỂN, QUẢN LÝ VÀ KHAI THÁC QUỸ ĐẤT"
        self.assertIn([title, "Điều 78. Thu hồi đất vì mục đích quốc phòng, an ninh"],
                      [c.metadata["heading_path"] for c in chunks])
        for c in chunks:
            self.assertEqual(text[c.start_char:c.end_char], c.text)

    def test_chunk_spanning_two_sections_takes_the_section_holding_most_of_its_text(self):
        text = normalize("# Doc\n\n## A\n" + "alpha " * 5 + "\n\n## B\n" + "beta " * 60 + "\n")
        chunks = chunk_structure(text, size=1000, min_size=200)
        self.assertEqual(len(chunks), 1)  # mục A ngắn gộp với B
        self.assertEqual(chunks[0].metadata["heading_path"], ["Doc", "B"])
        self.assertEqual(chunk_prefix(document_title("x.txt", text), chunks[0].metadata["heading_path"]), "Doc > B")


def fake_embed(texts, **kwargs):
    return [[0.1] * EMBEDDING_DIMENSIONS for _ in texts], 1


class EndpointTest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, {"AI_SERVICE_TOKEN": TOKEN})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = TestClient(main.app)

    def post(self, path, data):
        return self.client.post(path, files={"file": ("Luật Đất đai 2024.txt", LAW.encode())},
                                data=data, headers={"X-Internal-Token": TOKEN})

    def test_metadata_prefix_changes_only_the_embedded_input(self):
        data = {"method": "structure", "params": '{"size": 500}'}
        with mock.patch.object(main, "embed", side_effect=fake_embed) as fake:
            plain = self.post("/chunk-embed", data)
            ctx = self.post("/chunk-embed", {**data, "metadata_prefix": "true"})
        self.assertEqual(plain.status_code, 200, plain.text)
        self.assertEqual(ctx.status_code, 200, ctx.text)
        plain_inputs, ctx_inputs = fake.call_args_list[0].args[0], fake.call_args_list[1].args[0]
        p, c = plain.json(), ctx.json()
        self.assertFalse(p["metadata_prefix"])
        self.assertTrue(c["metadata_prefix"])
        self.assertEqual([x["text"] for x in p["chunks"]], [x["text"] for x in c["chunks"]])
        self.assertEqual([x["context"] for x in p["chunks"]], [x["context"] for x in c["chunks"]])
        self.assertEqual(plain_inputs, [x["text"] for x in p["chunks"]])
        self.assertEqual(ctx_inputs, [f'{x["context"]}\n\n{x["text"]}' for x in c["chunks"]])
        self.assertTrue(all(x["context"].startswith("Luật Đất đai 2024") for x in c["chunks"]))
        self.assertTrue(all("start_char" in x and "heading_path" in x["metadata"] for x in c["chunks"]))

    def test_chunk_preview_returns_the_prefix_without_embedding(self):
        with mock.patch.object(main, "embed") as fake:
            r = self.post("/chunk", {"method": "structure", "params": '{"size": 500}'})
            fake.assert_not_called()
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(all(x["context"] for x in r.json()["chunks"]))

    def test_fixed_chunks_get_the_document_title_only(self):
        with mock.patch.object(main, "embed", side_effect=fake_embed):
            r = self.post("/chunk-embed", {"method": "fixed", "params": '{"size": 400}', "metadata_prefix": "true"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual({x["context"] for x in r.json()["chunks"]}, {"Luật Đất đai 2024"})


if __name__ == "__main__":
    unittest.main()
