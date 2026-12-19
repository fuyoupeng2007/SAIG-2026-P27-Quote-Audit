"""Local template adapter. No Excel process, external links, macros or Python eval."""
from decimal import Decimal as D, DecimalException, localcontext, ROUND_HALF_UP
from io import BytesIO
import re
from zipfile import ZipFile
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter as col, range_boundaries
from .quote_engine import (Quote, Price, Point, Line, Totals, PRICE, POINT, QUOTE, NOTICE,
                           FIRST, formulas, fmt, number)

SHEETS = {
    PRICE: (Price, ["物料编码", "物料名称", "计价单位", "未税单价（元）"], [23, 40, 24, 28]),
    POINT: (Point, ["点位号", "点位名称", "物料编码", "宽 / 长 (m)", "高 (m)", "数量"], [16, 32, 20, 16, 16, 14]),
    QUOTE: (Line, ["点位号", "物料编码", "物料名称", "宽 / 长 (m)", "高 (m)", "数量", "单位", "单价", "计价量", "未税小计"],
            [17, 14, 24, 14, 11, 10, 10, 14, 14, 19]),
}
LABELS = ["未税合计", "报价税率", "税额", "含税总计", "人民币大写"]
TOKEN = re.compile(r"\d+(?:\.\d*)?|\.\d+|[A-Z]{1,3}[1-9]\d{0,4}|SUM|ROUND|[(),:+*/-]")


class Evaluator:
    def __init__(self, sheet):
        self.sheet = sheet
        self.memo = {}
        self.active = set()
        self.budget = 60000

    def cell(self, addr):
        if addr in self.memo:
            return self.memo[addr]
        if addr in self.active or len(self.active) >= 40:
            raise ValueError("循环或引用过深")
        x, y, _, _ = range_boundaries(addr)
        if x > 20 or y > 520:
            raise ValueError("引用越界")
        self.active.add(addr)
        try:
            raw = self.sheet[addr].value
            if self.sheet[addr].data_type == "f":
                val = self.evaluate(str(raw))
            else:
                val = number(str(raw))
                if val is None:
                    raise ValueError("无效引用")
            self.memo[addr] = val
            return val
        finally:
            self.active.remove(addr)

    def evaluate(self, formula):
        src = re.sub(r"\s+", "", formula[1:].upper().replace("$", ""))
        tokens = TOKEN.findall(src)
        if not src or "".join(tokens) != src or len(tokens) > 100 or len(src) > 240:
            raise ValueError("不支持的公式")
        tokens.append("")
        pos = 0

        def take(want=None):
            nonlocal pos
            token = tokens[pos]
            if not token or (want and token != want):
                raise ValueError("公式语法错误")
            pos += 1
            return token

        def expr(level=0):
            self.budget -= 1
            if self.budget < 0:
                raise ValueError("公式超出限制")
            t = take()
            if t in ("+", "-"):
                result = expr(3) * (-1 if t == "-" else 1)
            elif t == "(":
                result = expr()
                take(")")
            elif t == "ROUND":
                take("(")
                value = expr()
                take(",")
                places = expr()
                if not -8 <= places <= 8 or places != int(places):
                    raise ValueError("精度越界")
                result = value.quantize(D(1).scaleb(-int(places)), rounding=ROUND_HALF_UP)
                take(")")
            elif t == "SUM":
                take("(")
                result = D(0)
                while True:
                    if pos+1 < len(tokens) and tokens[pos+1] == ":":
                        start = take()
                        take(":")
                        a, b, c, d = range_boundaries(start+":"+take())
                        if not (1 <= a <= c <= 20 and 1 <= b <= d <= 520):
                            raise ValueError("范围越界")
                        self.budget -= (c-a+1)*(d-b+1)
                        if self.budget < 0:
                            raise ValueError("范围过大")
                        result += sum(self.cell(f"{col(x)}{y}") for x in range(a,c+1) for y in range(b,d+1))
                    else:
                        result += expr()
                    if tokens[pos] != ",":
                        break
                    take(",")
                take(")")
            elif t[0].isalpha():
                result = self.cell(t)
            else:
                result = D(t)
            while (power := {"+":1, "-":1, "*":2, "/":2}.get(tokens[pos], 0)) > level:
                op = take()
                rhs = expr(power)
                if op == "+": result += rhs
                elif op == "-": result -= rhs
                elif op == "*": result *= rhs
                else: result /= rhs
            return result

        with localcontext() as ctx:
            ctx.prec, ctx.Emax, ctx.Emin = 64, 100, -100
            value = expr()
            if tokens[pos]:
                raise ValueError("多余字符")
            return value


def export_xlsx(book: Quote) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    expected = formulas(book)
    for title, items in zip(SHEETS, [book.prices, book.points, book.lines]):
        model, headers, widths = SHEETS[title]
        ws = wb.create_sheet(title)
        ws.freeze_panes = "C5"
        ws.sheet_view.showGridLines = False
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.orientation = "landscape"
        ws.page_setup.paperSize = ws.PAPERSIZE_A4
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.print_title_rows = "1:4"
        ws.sheet_properties.tabColor = "087F71" if title == QUOTE else "193B54"
        for j, width in enumerate(widths, 1):
            ws.column_dimensions[col(j)].width = width

        def put(r, j, value, bg="FFFFFF", fg="16334B", bold=False, form=False, style=None, end=None):
            if end:
                ws.merge_cells(start_row=r, start_column=j, end_row=r, end_column=end)
            c = ws.cell(r, j)
            c.value = value
            if isinstance(value, str) and not form:
                c.data_type = "s"
            c.fill = PatternFill("solid", fgColor=bg)
            c.font = Font(name="微软雅黑", size=15 if r == 1 else 10, bold=bold, color=fg)
            c.alignment = Alignment(vertical="center", horizontal="right" if style else "left", indent=1)
            if style: c.number_format = style
            ws.row_dimensions[r].height = 32 if r == 1 else 24

        put(1, 1, "蜂鸟创意   /   江岸区活动布置    ·    "+title, "15364A", "FFFFFF", True, end=len(headers))
        put(2, 1, NOTICE, "FFE8E2", "A5392A", True, end=len(headers))
        if title == PRICE:
            put(3, 1, "约定税率", bold=True)
            put(3, 2, D(book.agreed_rate), style="0.00####%")
        else:
            put(3, 1, "尺寸按米填写，非适用尺寸填 1    /    人民币 CNY    /    计价量保留六位，金额保留两位", end=len(headers))
        for j, label in enumerate(headers, 1):
            put(4, j, label, "087F71", "FFFFFF", True)
        for r, obj in enumerate(items, FIRST):
            for j, key in enumerate(model.model_fields, 1):
                value = getattr(obj, key)
                addr = f"{col(j)}{r}"
                form = title == QUOTE and addr in expected
                numeric = key in ("price", "width", "height", "count", "basis", "subtotal")
                style = ("#,##0.00######" if key in ("price", "subtotal") else "0" if key == "count" else "0.0#######") if numeric else None
                put(r, j, expected[addr] if form else D(value) if numeric else value,
                    "F0F6F8" if r%2 else "FFFFFF", form=form, style=style)
        n = FIRST+len(items)
        ws.auto_filter.ref = f"A4:{col(len(headers))}{n-1}"
        if title == QUOTE:
            for i, label in enumerate(LABELS):
                r = n+i
                addr = f"J{r}"
                bg = "C7EFE6" if i == 3 else "DFEAF0"
                put(r, 1, label, bg, bold=True, end=9 if i != 4 else None)
                if i == 4:
                    put(r, 2, book.totals.upper, bg, bold=True, end=10)
                else:
                    put(r, 10, expected.get(addr, D(book.totals.rate)), bg, bold=True,
                        form=i!=1, style="0.00####%" if i==1 else "#,##0.00")
            n += 5
        put(n, 1, NOTICE, "FFE8E2", "A5392A", True, end=len(headers))
    wb.active = 2
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def import_xlsx(data: bytes) -> Quote:
    with ZipFile(BytesIO(data)) as z:
        if len(z.infolist()) > 100 or sum(i.file_size for i in z.infolist()) > 8_000_000:
            raise ValueError("模板文件过大")
    raw, cached = [load_workbook(BytesIO(data), data_only=mode, keep_links=False) for mode in (False, True)]
    rows = {}
    for title, (model, headers, _) in SHEETS.items():
        if title not in raw.sheetnames:
            raise ValueError("缺少工作表 "+title)
        ws = raw[title]
        if ws.max_row > 520 or ws.max_column > 20 or [ws.cell(4,j).value for j in range(1,len(headers)+1)] != headers:
            raise ValueError("请使用下载的三表模板并保留表头")
        ev = Evaluator(ws)

        def read(addr):
            c = ws[addr]
            if c.data_type == "f":
                if title != QUOTE:
                    return "#非模板公式"
                try:
                    return fmt(ev.cell(addr))
                except (DecimalException, ValueError, TypeError, RecursionError):
                    return "#VALUE!"
            value = cached[title][addr].value
            if value is None: return ""
            if c.data_type == "n":
                return fmt(D(str(value)))
            return str(value)

        if title == PRICE:
            rate = read("B3")
        stop = LABELS[0] if title == QUOTE else NOTICE
        end = next((r for r in range(FIRST, ws.max_row+1) if ws.cell(r,1).value == stop), ws.max_row+1)
        if title == QUOTE and end > ws.max_row:
            raise ValueError("缺少未税合计定位行")
        rows[title] = [model(**{key:read(f"{col(j)}{r}") for j,key in enumerate(model.model_fields,1)})
                       for r in range(FIRST, end)]
    totals = Totals(**{key:read(f"{'B' if i==4 else 'J'}{end+i}") for i,key in enumerate(Totals.model_fields)})
    book = Quote(prices=rows[PRICE], points=rows[POINT], lines=rows[QUOTE], agreed_rate=rate, totals=totals)
    standard = formulas(book)
    for addr, expected in standard.items():
        actual = "" if ws[addr].value is None else str(ws[addr].value)
        if ws[addr].data_type != "f" or actual.upper().replace(" ", "").replace("$", "") != expected:
            book.deviations[addr] = actual[:240]
    for row in ws.iter_rows(min_row=FIRST, max_row=end+4, max_col=10):
        for cell in row:
            if cell.data_type == "f" and cell.coordinate not in standard:
                book.deviations[cell.coordinate] = str(cell.value)[:240]
    return book
