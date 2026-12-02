#!/usr/bin/env python3
"""Đọc / ghi tab "Remote config" trong file .xlsx checklist PO mà không làm hỏng file (luật ở conventions.md §7).

Ghi thẳng XML của đúng sheet trong zip (không lưu bằng openpyxl, vì openpyxl làm mất ảnh, comment, metadata):
giá trị dạng inline string; ô ghi dùng style hiện có của sheet (font, cỡ chữ, căn lề, nền thật), không tô màu đánh
dấu, để copy lên file thật không phải chỉnh style; phần bỏ thì gạch ngang chữ (không xoá); entry khác giữ nguyên byte.

  rc_sheet.py dump  <file.xlsx>                          # in các dòng: số dòng, Key, Type, Default, Meaning, Version note
  rc_sheet.py dump  <file.xlsx> --key ads_config --full  # in đủ nội dung ô của vài key
  rc_sheet.py apply <file.xlsx> <plan.json> --label "RC v1.3.0" [--dry-run]
  rc_sheet.py plain <file.xlsx> --label "bỏ nền"         # bỏ nền cam cũ + nền trùng màu chữ (đen) của file xuất

plan.json (cột ghi bằng chữ cái hoặc tên header; dòng chỉ bằng "cell" hoặc "key"):
  {"edits": [
    {"key": "ads_config", "col": "Version note", "append": "v1.3.0: thêm inter_resume (P6299)"},
    {"key": "resume_config", "col": "Meaning", "text": "Màn resume:\\nwelcome = ..."},
    {"cell": "C23", "runs": [["{\\n  \\"a\\": 1", false], [",\\n  \\"old\\": 2", true], ["\\n}", false]]},
    {"key": "old_key", "strike_row": true},
    {"new_row": {"Key": "new_key", "Type": "Boolean", "Default": "true", "Meaning": "...", "Version note": "Từ v1.3.0 (P1)"}}
  ]}
  - append: nối "; <chữ>" vào nội dung cũ (giữ các đoạn đang gạch).
  - text / runs: thay nội dung ô; runs = [[chữ, gạch?], ...]. Ô có hyperlink tự sinh thì bỏ hyperlink.
  - strike_row: gạch Key/Type/Default/Meaning của dòng (không gạch Version note).
  - new_row: thêm dòng ở cuối bảng, style = style hay gặp nhất của từng cột (không lấy dòng cuối: có thể đang gạch).
  - Không tô màu đánh dấu (user chốt 02/12/2026); bỏ nền cam cũ / nền trùng màu chữ nếu ô đang có. Phần thay đổi liệt kê
    trong báo cáo.
"""
import argparse
import datetime
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

HEADERS = ("key", "type", "default", "meaning", "version note", "version")
OLD_HIGHLIGHT = "F4B084"  # nền cam các bản skill trước (≤ 2.7.0) tô cho ô sửa; user bỏ 02/12/2026


def die(msg):
    print(f"❌ {msg}", file=sys.stderr)
    sys.exit(1)


def col_idx(letters):
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n


def col_letter(n):
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def split_ref(ref):
    m = re.fullmatch(r"([A-Z]+)(\d+)", ref)
    if not m:
        die(f"ô không hợp lệ: {ref}")
    return m.group(1), int(m.group(2))


# ---------- đọc bằng openpyxl (chỉ đọc) ----------

def load_ws(path, sheet):
    try:
        import openpyxl
    except ImportError:
        die("cần openpyxl: pip3 install openpyxl")
    wb = openpyxl.load_workbook(path, rich_text=True)
    name = sheet or next((n for n in wb.sheetnames if n.strip().lower() == "remote config"), None) \
        or next((n for n in wb.sheetnames if "remote" in n.lower()), None)
    if not name or name not in wb.sheetnames:
        die(f"không thấy tab Remote config (có: {', '.join(wb.sheetnames)}); dùng --sheet")
    return wb[name], name


def header_map(ws):
    for row in ws.iter_rows(min_row=1, max_row=10):
        cols = {}
        for c in row:
            v = str(c.value or "").strip().lower()
            if v in HEADERS:
                cols[v] = c.column_letter
        if "key" in cols:
            if "version note" not in cols and "version" in cols:
                cols["version note"] = cols["version"]
            return row[0].row, cols
    die("không thấy dòng header có cột Key")


def plain(v):
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    try:
        return "".join(p if isinstance(p, str) else p.text for p in v)
    except TypeError:
        return str(v)


def runs_of(v):
    """[(text, struck)] của 1 ô; ô thường là 1 run không gạch."""
    if v is None:
        return []
    if isinstance(v, str) or not hasattr(v, "__iter__"):
        return [(str(v), False)]
    out = []
    for p in v:
        if isinstance(p, str):
            out.append((p, False))
        else:
            out.append((p.text, bool(p.font and p.font.strike)))
    return out


def fill_rgb(c):
    """Màu nền của ô ('' nếu không có nền)."""
    if not c.fill or c.fill.patternType in (None, "none"):
        return ""
    rgb = getattr(c.fill.fgColor, "rgb", None)
    return rgb if isinstance(rgb, str) else "?"


def bad_fill(c):
    """Nền cần bỏ: nền cam của bản skill cũ, hoặc nền trùng màu chữ (file xuất từ Lark hay gán nền = màu chữ,
    Excel / WPS thấy đen kịt). Nền thật của sheet (vd xám nhạt) thì giữ."""
    f = fill_rgb(c)[-6:].upper()
    if not f:
        return False
    font = c.font.color.rgb if c.font and c.font.color and isinstance(c.font.color.rgb, str) else ""
    return f == OLD_HIGHLIGHT or f == font[-6:].upper()


def cell_flags(c):
    f = []
    if fill_rgb(c):
        f.append(f"nền cần bỏ #{fill_rgb(c)[-6:]}" if bad_fill(c) else f"nền #{fill_rgb(c)[-6:]}")
    if c.font and c.font.strike:
        f.append("gạch")
    elif any(s for _, s in runs_of(c.value)):
        f.append("gạch 1 phần")
    if c.hyperlink:
        f.append("link")
    return f


def data_rows(ws, hrow, cols):
    kc = cols["key"]
    last = hrow
    for r in range(hrow + 1, ws.max_row + 1):
        if any(plain(ws[f"{c}{r}"].value).strip() for c in cols.values()):
            last = r
    return [r for r in range(hrow + 1, last + 1) if plain(ws[f"{kc}{r}"].value).strip()], last


def cmd_dump(a):
    ws, name = load_ws(a.xlsx, a.sheet)
    hrow, cols = header_map(ws)
    rows, last = data_rows(ws, hrow, cols)
    order = [h for h in ("key", "type", "default", "meaning", "version note") if h in cols]
    print(f"Tab '{name}' · header dòng {hrow} · cột: " + ", ".join(f"{h}={cols[h]}" for h in order)
          + f" · dòng dữ liệu cuối: {last}")
    keys = set(a.key or [])
    for r in rows:
        key = plain(ws[f"{cols['key']}{r}"].value).strip()
        if keys and key not in keys:
            continue
        flags = sorted({f for h in order for f in cell_flags(ws[f"{cols[h]}{r}"])})
        if a.full:
            print(f"\n--- dòng {r}: {key} {flags or ''}")
            for h in order:
                c = ws[f"{cols[h]}{r}"]
                txt = "".join(f"~~{t}~~" if s else t for t, s in runs_of(c.value))
                print(f"[{cols[h]}{r} {h}{' ' + ','.join(cell_flags(c)) if cell_flags(c) else ''}]\n{txt}")
        else:
            vals = [plain(ws[f"{cols[h]}{r}"].value).split("\n")[0][:50] for h in order[1:]]
            print(f"{r:>4} | {key[:40]:<40} | " + " | ".join(vals) + (f"  [{', '.join(flags)}]" if flags else ""))


# ---------- ghi XML ----------

def block(xml, tag):
    m = re.search(r"<%s\b([^>]*)>(.*?)</%s>" % (tag, tag), xml, re.S)
    if not m:
        die(f"styles.xml thiếu <{tag}>")
    return m


def items_of(body, tag):
    return re.findall(r"<%s\b[^>]*?/>|<%s\b[^>]*>.*?</%s>" % (tag, tag, tag), body, re.S)


def add_item(xml, tag, item):
    m = block(xml, tag)
    n = len(items_of(m.group(2), tag[:-1] if tag != "cellXfs" else "xf"))
    attrs = re.sub(r'count="\d+"', 'count="%d"' % (n + 1), m.group(1))
    new = "<%s%s>%s%s</%s>" % (tag, attrs, m.group(2), item, tag)
    return xml[:m.start()] + new + xml[m.end():], n


def set_attr(tag_open, name, value):
    if re.search(r'\s%s="[^"]*"' % name, tag_open):
        return re.sub(r'(\s%s=")[^"]*(")' % name, r"\g<1>%s\2" % value, tag_open)
    return re.sub(r"(/?>)$", r' %s="%s"\1' % (name, value), tag_open, count=1)


class Styles:
    def __init__(self, xml):
        self.xml = xml
        self.cache = {}
        self.strike_fonts = {}

    def xfs(self):
        return items_of(block(self.xml, "cellXfs").group(2), "xf")

    def fonts(self):
        return items_of(block(self.xml, "fonts").group(2), "font")

    def font_of(self, s):
        xf = self.xfs()[s]
        m = re.search(r'fontId="(\d+)"', xf)
        return self.fonts()[int(m.group(1)) if m else 0]

    def strike_font(self, font_id):
        if font_id not in self.strike_fonts:
            f = self.fonts()[font_id]
            if "<strike" in f:
                self.strike_fonts[font_id] = font_id
            else:
                nf = "<font><strike/></font>" if f.endswith("/>") else re.sub(r"^(<font\b[^>]*>)", r"\1<strike/>", f)
                self.xml, idx = add_item(self.xml, "fonts", nf)
                self.strike_fonts[font_id] = idx
        return self.strike_fonts[font_id]

    def _rgb(self, tag, items, idx, child):
        m = re.search(r'<%s\b[^>]*\srgb="([0-9A-Fa-f]{6,8})"' % child, items[idx]) if idx < len(items) else None
        return m.group(1)[-6:].upper() if m else ""

    def bad_fill_xf(self, head):
        """xf này có nền cần bỏ (xem bad_fill)?"""
        fm = re.search(r'fillId="(\d+)"', head)
        if not fm or fm.group(1) == "0":
            return False
        fills = items_of(block(self.xml, "fills").group(2), "fill")
        f = self._rgb("fills", fills, int(fm.group(1)), "fgColor")
        if not f or "solid" not in fills[int(fm.group(1))]:
            return False
        om = re.search(r'fontId="(\d+)"', head)
        font = self._rgb("fonts", self.fonts(), int(om.group(1)) if om else 0, "color")
        return f == OLD_HIGHLIGHT or f == font

    def normal_fill(self, s):
        """fillId của style s nếu là nền thật, '0' nếu s không nền / nền cần bỏ."""
        head = re.match(r"<xf\b[^>]*?/?>", self.xfs()[s]).group(0)
        m = re.search(r'fillId="(\d+)"', head)
        return "0" if not m or self.bad_fill_xf(head) else m.group(1)

    def variant(self, s, strike, normal_fill="0"):
        """Style s giữ nguyên (font, cỡ chữ, căn lề, viền, nền thật); nền cam cũ / nền trùng màu chữ thì thay bằng nền
        thường của cột (normal_fill); gạch chữ nếu strike."""
        key = (s, strike, normal_fill)
        if key not in self.cache:
            xf = self.xfs()[s]
            head = re.match(r"<xf\b[^>]*?/?>", xf).group(0)
            new_head = head
            if self.bad_fill_xf(head):
                new_head = set_attr(set_attr(new_head, "fillId", normal_fill), "applyFill", "0" if normal_fill == "0" else "1")
            if strike:
                m = re.search(r'fontId="(\d+)"', head)
                new_head = set_attr(set_attr(new_head, "fontId", self.strike_font(int(m.group(1)) if m else 0)),
                                    "applyFont", "1")
            if new_head == head:
                self.cache[key] = s
            else:
                self.xml, idx = add_item(self.xml, "cellXfs", xf.replace(head, new_head, 1))
                self.cache[key] = idx
        return self.cache[key]

    def rpr(self, s, strike):
        f = self.font_of(s)
        inner = "" if f.endswith("/>") else re.sub(r"^<font\b[^>]*>|</font>$", "", f)
        inner = re.sub(r"<strike\b[^>]*/>|<strike\b[^>]*>.*?</strike>", "", inner)
        inner = re.sub(r"<name\b", "<rFont", inner).replace("</name>", "</rFont>")
        return "<rPr>%s%s</rPr>" % ("<strike/>" if strike else "", inner)


def inline_plain(text):
    return '<is><t xml:space="preserve">%s</t></is>' % escape(text)


def inline_runs(styles, s, runs):
    rs = "".join('<r>%s<t xml:space="preserve">%s</t></r>' % (styles.rpr(s, st), escape(t)) for t, st in runs if t)
    return "<is>%s</is>" % rs


class Sheet:
    def __init__(self, xml):
        self.xml = xml

    def row_re(self, r):
        return re.compile(r'<row\b(?=[^>]*\sr="%d")[^>]*?(?:/>|>.*?</row>)' % r, re.S)

    def cell_re(self, ref):
        return re.compile(r'<c\b(?=[^>]*\sr="%s")[^>]*?(?:/>|>.*?</c>)' % ref, re.S)

    def get_cell(self, ref):
        m = self.cell_re(ref).search(self.xml)
        return m

    def style_of(self, ref):
        m = self.get_cell(ref)
        if m:
            sm = re.search(r'\ss="(\d+)"', re.match(r"<c\b[^>]*>", m.group(0)).group(0))
            return int(sm.group(1)) if sm else 0
        return None

    def ensure_row(self, r, attrs=""):
        if self.row_re(r).search(self.xml):
            return
        new = '<row r="%d"%s></row>' % (r, attrs)
        sd = re.search(r"<sheetData\s*/>", self.xml)
        if sd:
            self.xml = self.xml[:sd.start()] + "<sheetData>%s</sheetData>" % new + self.xml[sd.end():]
            return
        for m in re.finditer(r'<row\b[^>]*\sr="(\d+)"', self.xml):
            if int(m.group(1)) > r:
                self.xml = self.xml[:m.start()] + new + self.xml[m.start():]
                return
        i = self.xml.index("</sheetData>")
        self.xml = self.xml[:i] + new + self.xml[i:]

    def put_cell(self, ref, cell_xml):
        m = self.get_cell(ref)
        if m:
            self.xml = self.xml[:m.start()] + cell_xml + self.xml[m.end():]
            return
        col, r = split_ref(ref)
        self.ensure_row(r)
        rm = self.row_re(r).search(self.xml)
        row = rm.group(0)
        if row.endswith("/>"):
            row = row[:-2] + "></row>"
        open_end = row.index(">") + 1
        pos = len(row) - len("</row>")
        for cm in re.finditer(r'<c\b[^>]*\sr="([A-Z]+)\d+"', row):
            if col_idx(cm.group(1)) > col_idx(col):
                pos = cm.start()
                break
        pos = max(pos, open_end)
        row = row[:pos] + cell_xml + row[pos:]
        self.xml = self.xml[:rm.start()] + row + self.xml[rm.end():]

    def drop_hyperlink(self, ref):
        new = re.sub(r'<hyperlink\b(?=[^>]*\sref="%s")[^>]*/>' % ref, "", self.xml)
        new = re.sub(r"<hyperlinks>\s*</hyperlinks>", "", new)
        changed = new != self.xml
        self.xml = new
        return changed

    def grow_dimension(self, r):
        m = re.search(r'<dimension ref="([A-Z]+\d+):([A-Z]+)(\d+)"', self.xml)
        if m and int(m.group(3)) < r:
            self.xml = self.xml[:m.start()] + '<dimension ref="%s:%s%d"' % (m.group(1), m.group(2), r) \
                + self.xml[m.end():]


def sheet_path(z, name):
    wb = z.read("xl/workbook.xml").decode("utf-8")
    rels = z.read("xl/_rels/workbook.xml.rels").decode("utf-8")
    for tag in re.findall(r"<sheet\b[^>]*>", wb):
        n = re.search(r'\sname="([^"]*)"', tag).group(1)
        n = n.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"')
        if n == name:
            rid = re.search(r'\sr:id="([^"]+)"', tag).group(1)
            rel = next(t for t in re.findall(r"<Relationship\b[^>]*>", rels) if re.search(r'\sId="%s"' % re.escape(rid), t))
            target = re.search(r'Target="([^"]+)"', rel).group(1)
            return target.lstrip("/") if target.startswith("/") else "xl/" + target
    die(f"không thấy sheet {name} trong workbook.xml")


def resolve_col(cols, c):
    if re.fullmatch(r"[A-Z]+", c or ""):
        return c
    key = (c or "").strip().lower()
    if key in cols:
        return cols[key]
    die(f"không có cột '{c}' (header: {', '.join(cols)})")


def cmd_apply(a):
    plan = json.load(open(a.plan, encoding="utf-8"))
    edits = plan.get("edits") or []
    ws, name = load_ws(a.xlsx, a.sheet)
    hrow, cols = header_map(ws)
    rows, last = data_rows(ws, hrow, cols)
    key_row = {}
    for r in rows:
        key_row.setdefault(plain(ws[f"{cols['key']}{r}"].value).strip(), r)

    with zipfile.ZipFile(a.xlsx) as z:
        infos = z.infolist()
        data = {i.filename: z.read(i.filename) for i in infos}
        spath = sheet_path(z, name)
    styles = Styles(data["xl/styles.xml"].decode("utf-8"))
    sheet = Sheet(data[spath].decode("utf-8"))

    expect = {}   # ref -> (runs, strike_whole)
    log = []
    next_row = last + 1
    tmpl_row = rows[-1] if rows else hrow

    def column_style(col):
        """Style hay gặp nhất của cột trong các dòng dữ liệu (dòng cuối có thể đang gạch / có nền lạ)."""
        seen = [sheet.style_of(f"{col}{r}") for r in rows]
        seen = [x for x in seen if x is not None]
        return max(set(seen), key=seen.count) if seen else 0

    def base_style(ref):
        s = sheet.style_of(ref)
        if s is None:
            col, _ = split_ref(ref)
            s = column_style(col)
        return s

    def write(ref, runs, strike_whole=False, keep_content=False):
        s = base_style(ref)
        flags = [st for t, st in runs if t]
        partial = any(flags) and not all(flags)
        if flags and all(flags):
            strike_whole = True  # gạch hết = gạch cả ô bằng font, không cần rich text
        ns = styles.variant(s, strike_whole, styles.normal_fill(column_style(split_ref(ref)[0])))
        if keep_content:
            m = sheet.get_cell(ref)
            open_tag = re.match(r"<c\b[^>]*?/?>", m.group(0)).group(0) if m else '<c r="%s"/>' % ref
            new_open = set_attr(open_tag, "s", ns)
            cell = m.group(0).replace(open_tag, new_open, 1) if m else new_open
        else:
            body = inline_runs(styles, s, runs) if partial else inline_plain("".join(t for t, _ in runs))
            cell = '<c r="%s" s="%d" t="inlineStr">%s</c>' % (ref, ns, body)
        sheet.put_cell(ref, cell)
        expect[ref] = (runs, strike_whole)

    for e in edits:
        if "new_row" in e:
            r = next_row
            next_row += 1
            for c in e["new_row"]:
                ref0 = f"{resolve_col(cols, c)}{r}"
                if sheet.style_of(ref0) is not None:   # dòng trống đã định dạng sẵn: lấy style chuẩn của cột
                    sheet.put_cell(ref0, '<c r="%s" s="%d"/>' % (ref0, column_style(split_ref(ref0)[0])))
            sm = re.search(r'<row\b(?=[^>]*\sr="%d")[^>]*\sspans="([^"]+)"' % tmpl_row, sheet.xml)
            sheet.ensure_row(r, ' spans="%s"' % sm.group(1) if sm else "")
            for c, v in e["new_row"].items():
                write(f"{resolve_col(cols, c)}{r}", [(str(v), False)])
            sheet.grow_dimension(r)
            log.append(f"thêm dòng {r}: {e['new_row'].get('Key') or e['new_row'].get('key')}")
            continue
        if "cell" in e:
            ref = e["cell"]
        elif "key" in e:
            if e["key"] not in key_row:
                die(f"không thấy key '{e['key']}' trong cột Key")
            r = key_row[e["key"]]
            if e.get("strike_row"):
                for h in ("key", "type", "default", "meaning"):
                    if h in cols:
                        ref = f"{cols[h]}{r}"
                        cur = runs_of(ws[ref].value)
                        if any(st for _, st in cur):
                            write(ref, [(t, True) for t, _ in cur])
                        else:
                            write(ref, cur, strike_whole=True, keep_content=True)
                log.append(f"gạch dòng {r} ({e['key']})")
                continue
            ref = f"{resolve_col(cols, e.get('col'))}{r}"
        else:
            die(f"edit thiếu cell / key / new_row: {e}")
        cur = runs_of(ws[ref].value)
        if "append" in e:
            while cur and not cur[-1][0].rstrip():
                cur = cur[:-1]
            if cur:
                cur[-1] = (cur[-1][0].rstrip(), cur[-1][1])
                runs = cur + [("; " + e["append"], False)]
            else:
                runs = [(e["append"], False)]
            write(ref, runs)
            log.append(f"{ref}: nối '{e['append']}'")
        elif "text" in e or "runs" in e:
            runs = [(e["text"], False)] if "text" in e else [(t, bool(s)) for t, s in e["runs"]]
            keep = "".join(t for t, s in runs if not s).strip()
            if any(s for _, s in runs) and keep[:1] in "{[":
                try:
                    json.loads(keep)
                except Exception as ex:
                    die(f"{ref}: bỏ phần gạch thì JSON còn lại không hợp lệ ({ex}) — cắt phần gạch lại")
            write(ref, runs)
            if sheet.drop_hyperlink(ref):
                log.append(f"{ref}: bỏ hyperlink tự sinh của ô")
            log.append(f"{ref}: ghi lại nội dung" + (" (có phần gạch)" if any(s for _, s in runs) else ""))
        elif e.get("strike"):
            if any(st for _, st in cur):
                write(ref, [(t, True) for t, _ in cur])
            else:
                write(ref, cur, strike_whole=True, keep_content=True)
            log.append(f"{ref}: gạch cả ô")
        else:
            die(f"edit không có thao tác (append / text / runs / strike / strike_row): {e}")

    data["xl/styles.xml"] = styles.xml.encode("utf-8")
    data[spath] = sheet.xml.encode("utf-8")
    finish(a, infos, data, spath, name, expect, log)


def finish(a, infos, data, spath, name, expect, log):
    """Ghi ra file tạm, kiểm lại; đạt thì sao lưu bản gốc rồi thay file (dry-run thì không ghi)."""
    print(f"Tab '{name}' ({spath}):")
    for l in log:
        print(f"  - {l}")
    tmp = tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False, dir=os.path.dirname(os.path.abspath(a.xlsx)))
    tmp.close()
    with zipfile.ZipFile(tmp.name, "w") as zo:
        for info in infos:
            zo.writestr(info, data[info.filename])
    problems = verify(a.xlsx, tmp.name, spath, name, expect)
    if problems:
        os.unlink(tmp.name)
        die("kiểm tra sau khi ghi không đạt, KHÔNG ghi file:\n  " + "\n  ".join(problems))
    if a.dry_run:
        os.unlink(tmp.name)
        print("dry-run: kiểm tra đạt, chưa ghi file")
        return
    stem, ext = os.path.splitext(a.xlsx)
    label = a.label or f"RC {datetime.date.today():%Y-%m-%d}"
    backup = f"{stem} (backup trước {label}){ext}"
    if not os.path.exists(backup):
        shutil.copy2(a.xlsx, backup)
    os.replace(tmp.name, a.xlsx)
    print(f"Đã ghi {a.xlsx}\nBản gốc: {backup}")


def cmd_plain(a):
    """Đưa các ô của tab về style thường: bỏ nền cam của bản skill cũ và nền trùng màu chữ của file xuất (xem
    bad_fill). Giữ font, gạch, căn lề, nội dung, nền thật của sheet."""
    ws, name = load_ws(a.xlsx, a.sheet)
    hrow, cols = header_map(ws)
    rows, last = data_rows(ws, hrow, cols)
    with zipfile.ZipFile(a.xlsx) as z:
        infos = z.infolist()
        data = {i.filename: z.read(i.filename) for i in infos}
        spath = sheet_path(z, name)
    styles = Styles(data["xl/styles.xml"].decode("utf-8"))
    sheet = Sheet(data[spath].decode("utf-8"))
    expect, colors = {}, {}
    letters = sorted(set(cols.values()), key=col_idx)
    normal = {}
    for col in letters:
        seen = [sheet.style_of(f"{col}{r}") for r in rows]
        seen = [x for x in seen if x is not None]
        normal[col] = styles.normal_fill(max(set(seen), key=seen.count)) if seen else "0"
    for r in range(hrow, last + 1):
        for col in letters:
            ref = f"{col}{r}"
            c = ws[ref]
            m = sheet.get_cell(ref)
            if not m or not bad_fill(c):
                continue
            colors[fill_rgb(c)[-6:]] = colors.get(fill_rgb(c)[-6:], 0) + 1
            open_tag = re.match(r"<c\b[^>]*?/?>", m.group(0)).group(0)
            sm = re.search(r'\ss="(\d+)"', open_tag)
            ns = styles.variant(int(sm.group(1)) if sm else 0, False, normal[col] if r != hrow else "0")
            sheet.put_cell(ref, m.group(0).replace(open_tag, set_attr(open_tag, "s", ns), 1))
            expect[ref] = (runs_of(c.value), False)
    if not expect:
        print(f"Tab '{name}': không có nền cam cũ hay nền trùng màu chữ, không cần sửa")
        return
    data["xl/styles.xml"] = styles.xml.encode("utf-8")
    data[spath] = sheet.xml.encode("utf-8")
    log = [f"bỏ nền {len(expect)} ô (dòng {hrow}–{last}): " + ", ".join(f"#{k} × {v}" for k, v in colors.items())]
    finish(a, infos, data, spath, name, {k: v for k, v in expect.items()}, log)


def verify(src, out, spath, name, expect):
    probs = []
    with zipfile.ZipFile(src) as za, zipfile.ZipFile(out) as zb:
        na, nb = [i.filename for i in za.infolist()], [i.filename for i in zb.infolist()]
        if na != nb:
            probs.append("danh sách entry trong zip đổi")
        changed = [n for n in na if n in nb and za.read(n) != zb.read(n)]
        extra = [n for n in changed if n not in (spath, "xl/styles.xml")]
        if extra:
            probs.append("entry ngoài dự kiến bị đổi: " + ", ".join(extra))
        for n in (spath, "xl/styles.xml"):
            try:
                ET.fromstring(zb.read(n))
            except ET.ParseError as e:
                probs.append(f"{n} không phải XML hợp lệ: {e}")
        sx = zb.read(spath).decode("utf-8")
        rows = [int(x) for x in re.findall(r'<row\b[^>]*\sr="(\d+)"', sx)]
        if rows != sorted(set(rows)):
            probs.append("số dòng bị trùng hoặc sai thứ tự")
        for rm in re.finditer(r"<row\b[^>]*?(?<!/)>(.*?)</row>", sx, re.S):
            cs = [col_idx(c) for c in re.findall(r'<c\b[^>]*\sr="([A-Z]+)\d+"', rm.group(1))]
            if cs != sorted(set(cs)):
                probs.append(f"ô trong dòng sai thứ tự: {rm.group(0)[:80]}")
    if probs:
        return probs
    try:
        import openpyxl
        ws = openpyxl.load_workbook(out, rich_text=True)[name]
    except Exception as e:
        return [f"openpyxl không mở được file mới: {e}"]
    for ref, (runs, strike_whole) in expect.items():
        c = ws[ref]
        got = plain(c.value)
        want = "".join(t for t, _ in runs)
        if got != want:
            probs.append(f"{ref}: nội dung đọc lại khác ({got[:40]!r} ≠ {want[:40]!r})")
        if bad_fill(c):
            probs.append(f"{ref}: còn nền #{fill_rgb(c)[-6:]} (nền cam cũ / trùng màu chữ)")
        if strike_whole and not (c.font and c.font.strike):
            probs.append(f"{ref}: chưa gạch")
        if any(s for _, s in runs) and not strike_whole and not all(s for _, s in runs):
            got_struck = "".join(t for t, s in runs_of(c.value) if s)
            if got_struck != "".join(t for t, s in runs if s):
                probs.append(f"{ref}: phần gạch đọc lại khác")
    return probs


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("dump")
    d.add_argument("xlsx")
    d.add_argument("--sheet")
    d.add_argument("--key", action="append")
    d.add_argument("--full", action="store_true")
    p = sub.add_parser("apply")
    p.add_argument("xlsx")
    p.add_argument("plan")
    p.add_argument("--sheet")
    p.add_argument("--label", help='nhãn bản backup, vd "RC v1.3.0"')
    p.add_argument("--dry-run", action="store_true")
    q = sub.add_parser("plain")
    q.add_argument("xlsx")
    q.add_argument("--sheet")
    q.add_argument("--label", help='nhãn bản backup, vd "bỏ nền"')
    q.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    a.xlsx = os.path.expanduser(a.xlsx)
    if not os.path.isfile(a.xlsx):
        die(f"không thấy file {a.xlsx}")
    {"dump": cmd_dump, "apply": cmd_apply, "plain": cmd_plain}[a.cmd](a)


if __name__ == "__main__":
    main()
