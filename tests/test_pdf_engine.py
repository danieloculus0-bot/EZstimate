"""PDF intake runs on BEANPDF alone. Synthetic documents only."""
import importlib.util
import io
import unittest

import beanpdf
from pypdf import PdfReader, PdfWriter

from ezstimate.engine import inspect_document


def ruled_bom():
    """A ruled parts table whose headings are not the aligned set the spatial reader looks for."""
    rows = [("ITEM", "QTY", "PART NUMBER", "DESCRIPTION"), ("1", "2", "SYN-101", "PLATE"), ("2", "4", "SYN-102", "GUSSET")]
    xs = [40, 80, 120, 230, 380]
    with beanpdf.open() as doc:
        page = doc.new_page(width=792, height=612)
        for i in range(len(rows) + 1):
            page.draw_line((xs[0], 60 + 18 * i), (xs[-1], 60 + 18 * i))
        for x in xs:
            page.draw_line((x, 60), (x, 60 + 18 * len(rows)))
        for i, row in enumerate(rows):
            for x, value in zip(xs, row):
                page.insert_text((x + 4, 73 + 18 * i), value, fontsize=8)
        return doc.tobytes()


def encrypted(user):
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(ruled_bom())))
    writer.encrypt(user, "owner")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


class PdfEngineTests(unittest.TestCase):
    def test_no_legacy_engine(self):
        for name in ("fitz", "pymupdf", "mupdf"):
            self.assertIsNone(importlib.util.find_spec(name), name)

    def test_ruled_bom_is_read(self):
        bom = inspect_document("synthetic.pdf", ruled_bom())["bom"]
        self.assertEqual([(b["part_number"], b["quantity"]) for b in bom], [("SYN-101", 2), ("SYN-102", 4)])

    def test_permission_only_encryption_is_read_and_a_password_is_refused(self):
        self.assertEqual(len(inspect_document("synthetic.pdf", encrypted(""))["bom"]), 2)
        with self.assertRaises(ValueError):
            inspect_document("synthetic.pdf", encrypted("secret"))


if __name__ == "__main__":
    unittest.main()
