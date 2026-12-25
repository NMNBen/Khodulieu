"""Các hàm dựng tài liệu Word dùng cho build_report.py."""
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from docx.enum.style import WD_STYLE_TYPE

FONT = "Times New Roman"
NAVY = RGBColor(0x0F, 0x2F, 0x5F)


def vn(value, digits=0):
    """Định dạng số kiểu Việt Nam: 1.234,5"""
    return f"{value:,.{digits}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def set_font(style, size, bold=False, color=None, name=FONT):
    style.font.name, style.font.size, style.font.bold, style.font.italic = name, Pt(size), bold, False
    fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
    for key in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        fonts.set(qn(key), name)
    for key in ("w:asciiTheme", "w:hAnsiTheme", "w:cstheme", "w:eastAsiaTheme"):
        fonts.attrib.pop(qn(key), None)
    if color is not None:
        style.font.color.rgb = color


class Report:
    def __init__(self, doc, refs):
        self.doc, self.refs, self.count, self.seen = doc, refs, {"Bảng": 0, "Hình": 0}, {}
        self._styles()

    def _styles(self):
        styles = self.doc.styles
        for level, size in ((1, 16), (2, 14), (3, 13)):
            st = styles[f"Heading {level}"]
            set_font(st, size, True, NAVY)
            f = st.paragraph_format
            f.space_before, f.space_after, f.keep_with_next = Pt(0 if level == 1 else 12), Pt(12 if level == 1 else 6), True
            f.line_spacing = 1.15
        for name, size, bold in (("KDL Than", 13, False), ("KDL Muc", 13, False), ("KDL O", 11, False), ("KDL Ma", 9, False), ("KDL Tieu de", 16, True), ("KDL Chu thich", 12, True)):
            st = styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
            st.base_style = None
            set_font(st, size, bold, NAVY if name == "KDL Tieu de" else RGBColor(0, 0, 0), "Consolas" if name == "KDL Ma" else FONT)
            f = st.paragraph_format
            f.space_before, f.space_after, f.line_spacing = Pt(0), Pt(6), 1.3
        for name, bold, left in (("toc 1", True, 0), ("toc 2", False, .6), ("table of figures", False, 0)):
            st = styles[name] if name in styles else styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH, builtin=True)
            set_font(st, 12, bold)
            f = st.paragraph_format
            f.left_indent, f.right_indent, f.space_after, f.line_spacing = Cm(left), Cm(.8), Pt(3), 1.1
        styles["KDL Than"].paragraph_format.first_line_indent = Cm(0.8)
        styles["KDL Than"].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        f = styles["KDL Muc"].paragraph_format
        f.left_indent, f.first_line_indent, f.space_after, f.alignment = Cm(1.1), Cm(-0.5), Pt(4), WD_ALIGN_PARAGRAPH.JUSTIFY
        for name in ("KDL O", "KDL Ma"):
            styles[name].paragraph_format.space_after, styles[name].paragraph_format.line_spacing = Pt(0), 1.05
        styles["KDL Tieu de"].paragraph_format.alignment = styles["KDL Chu thich"].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        styles["KDL Tieu de"].paragraph_format.space_after = Pt(12)

    # ---- văn bản ----
    def _rich(self, p, text):
        """**đậm** và `mã` trong một đoạn."""
        import re
        for part in re.split(r"(\*\*.+?\*\*|`.+?`)", text):
            if part.startswith("**"):
                p.add_run(part[2:-2]).bold = True
            elif part.startswith("`"):
                run = p.add_run(part[1:-1])
                run.font.name, run.font.size = "Consolas", Pt(p.style.font.size.pt - 2)
            elif part:
                p.add_run(part)
        return p

    def h(self, text, level=2):
        p = self.doc.add_heading(text, level)
        p.paragraph_format.page_break_before = level == 1
        return p

    def p(self, text, style="KDL Than"):
        return self._rich(self.doc.add_paragraph(style=style), text)

    def bullets(self, items):
        for item in items:
            self.p("•\u00a0\u00a0" + item, "KDL Muc")

    def title(self, text):
        p = self.doc.add_paragraph(text, style="KDL Tieu de")
        p.paragraph_format.page_break_before = True

    # ---- trường tự động ----
    def field(self, p, code, cached=""):
        for kind in ("begin", None, "separate", "text", "end"):
            run = p.add_run()
            if kind is None:
                el = OxmlElement("w:instrText")
                el.set(qn("xml:space"), "preserve")
                el.text = f" {code} "
                run._r.append(el)
            elif kind == "text":
                run.text = cached
            else:
                el = OxmlElement("w:fldChar")
                el.set(qn("w:fldCharType"), kind)
                run._r.append(el)

    def ref(self, key):
        return self.refs.get(key, "?")

    def caption(self, kind, key, text, after=False):
        self.count[kind] += 1
        self.seen[key] = f"{kind} {self.count[kind]}"
        p = self.doc.add_paragraph(style="KDL Chu thich")
        p.add_run(f"{kind} ")
        self.field(p, f"SEQ {kind} \\* ARABIC", str(self.count[kind]))
        p.add_run(f". {text}")
        p.paragraph_format.keep_with_next = not after
        p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(2 if after else 8), Pt(12 if after else 4)

    # ---- bảng, hình, mã ----
    def table(self, key, caption, headers, rows, widths, right=()):
        if caption:
            self.caption("Bảng", key, caption)
        t = self.doc.add_table(rows=1, cols=len(headers), style="Table Grid")
        t.alignment, t.autofit = WD_TABLE_ALIGNMENT.CENTER, False
        for values in rows:
            t.add_row()
        for i, values in enumerate([headers, *rows]):
            row = t.rows[i]
            props = row._tr.get_or_add_trPr()
            props.append(OxmlElement("w:cantSplit"))
            if i == 0:
                props.append(OxmlElement("w:tblHeader"))
            for j, (cell, value) in enumerate(zip(row.cells, values)):
                cell.width, cell.vertical_alignment = Cm(widths[j]), WD_CELL_VERTICAL_ALIGNMENT.CENTER
                p = cell.paragraphs[0]
                p.style = "KDL O"
                p.paragraph_format.space_before = p.paragraph_format.space_after = Pt(2.5)
                if i == 0:
                    p.add_run(str(value)).bold = True
                    self.shade(cell, "DCE8F8")
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                else:
                    self._rich(p, str(value))
                    if j in right:
                        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                if i < len(rows) and (len(rows) <= 9 or i < 2):  # bảng ngắn không bị tách trang
                    p.paragraph_format.keep_with_next = True
        self.gap()

    def shade(self, cell, fill):
        el = OxmlElement("w:shd")
        el.set(qn("w:val"), "clear")
        el.set(qn("w:fill"), fill)
        cell._tc.get_or_add_tcPr().append(el)

    def gap(self):
        p = self.doc.add_paragraph(style="KDL O")
        p.paragraph_format.space_after = Pt(4)

    def figure(self, path, key, caption, width=16.0):
        p = self.doc.add_paragraph(style="KDL O")
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.keep_with_next, p.paragraph_format.space_before = True, Pt(6)
        shape = p.add_run().add_picture(str(path), width=Cm(width))
        shape._inline.docPr.set("descr", caption)
        self.caption("Hình", key, caption, after=True)

    def code(self, text):
        t = self.doc.add_table(rows=1, cols=1, style="Table Grid")
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        cell = t.rows[0].cells[0]
        t.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        cell.width = Cm(16)
        self.shade(cell, "F3F5F8")
        lines = text.strip("\n").split("\n")
        for i, line in enumerate(lines):
            p = cell.paragraphs[0] if i == 0 else cell.add_paragraph()
            p.style = "KDL Ma"
            if i in (0, len(lines) - 1):
                p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(5 if i == 0 else 0), Pt(5 if i == len(lines) - 1 else 0)
            p.add_run(line)
        self.gap()
