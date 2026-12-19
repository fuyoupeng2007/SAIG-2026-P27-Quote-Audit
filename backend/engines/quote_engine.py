"""Stateless quote generation and reconciliation. Decimal strings retain invalid source cells."""
from decimal import Decimal as D, ROUND_HALF_UP, localcontext
import re
from pydantic import BaseModel, Field, ConfigDict

PRICE, POINT, QUOTE = "标准价格表", "点位清单", "物料报价单"
NOTICE = "本机离线运行 · 历史报价单不外传 · 当前为自拟示例数据"
FIRST = 5
UNITS = ("㎡", "延米", "件", "套")
DIGITS = "零壹贰叁肆伍陆柒捌玖"


def money(value: D) -> D:
    return value.quantize(D("0.01"), rounding=ROUND_HALF_UP)


def amount_to_rmb_upper(value: D | str | int) -> str:
    if isinstance(value, float):
        raise TypeError("请传入 Decimal 或十进制字符串")
    amount = money(D(value))
    if not 0 <= amount < 10**16:
        raise ValueError("金额越界")
    yuan, fraction = divmod(int(amount * 100), 100)
    result, zero = "", False
    for k in range(3, -1, -1):
        group = yuan // (10000**k) % 10000
        if not group:
            zero = bool(result)
            continue
        if result and (zero or group < 1000):
            result += "零"
        part, zero = "", False
        for j in range(3, -1, -1):
            digit = group // 10**j % 10
            if digit:
                part += ("零" if zero else "") + DIGITS[digit] + ("", "拾", "佰", "仟")[j]
                zero = False
            elif part:
                zero = True
        result += part + ("", "万", "亿", "兆")[k]
        zero = False
    jiao, fen = divmod(fraction, 10)
    return ((result or "零") + "元" + (DIGITS[jiao] + "角" if jiao else "零" if fen and yuan else "")
            + (DIGITS[fen] + "分" if fen else "整"))


def verify_rmb_upper(value: D | str | int, written: str) -> bool:
    """Only the canonical 元/整 form passes, including when 角 is the last digit."""
    return written == amount_to_rmb_upper(value)


def upper_reason(written: str, expected: str) -> str:
    if not written:
        return "未填写人民币大写"
    if any(c not in DIGITS + "拾佰仟万亿兆元角分整" for c in written):
        return "含非规范大写字，金额单位按模板写元"
    if expected == written + "整":
        return "末尾缺整"
    if written.replace("零", "") == expected.replace("零", ""):
        return "零字多写、漏写或位置错误"
    return "大写数值或位次与填报含税总计不符"


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", str_max_length=256, coerce_numbers_to_str=True)


class Price(Schema):
    sku: str
    name: str
    unit: str
    price: str


class Point(Schema):
    point: str
    place: str
    sku: str
    width: str
    height: str
    count: str


class Line(Schema):
    point: str
    sku: str
    name: str
    width: str
    height: str
    count: str
    unit: str
    price: str
    basis: str
    subtotal: str


class Totals(Schema):
    net: str
    rate: str
    tax: str
    total: str
    upper: str


class Quote(Schema):
    prices: list[Price] = Field(max_length=500)
    points: list[Point] = Field(max_length=500)
    lines: list[Line] = Field(max_length=500)
    agreed_rate: str
    totals: Totals
    # Only imported deviations from template formulas are retained.
    deviations: dict[str, str] = Field(default_factory=dict, max_length=1100)


class Finding(Schema):
    rule: str
    sheet: str
    row: int
    field: str
    point: str
    actual: str
    expected: str
    reason: str


class Report(BaseModel):
    book: Quote
    calculated: Totals
    revised: Totals | None
    findings: list[Finding]


def number(s: str) -> D | None:
    return D(s) if re.fullmatch(r"-?(?:\d{1,16}(?:\.\d{0,8})?|\.\d{1,8})", s) else None


def dec(s: str) -> D:
    return number(s) or D(0)


def fmt(d: D) -> str:
    return format(d, "f").rstrip("0").rstrip(".") if d.as_tuple().exponent < 0 else str(d)


def quantity(unit: str, width: str, height: str, count: str) -> D:
    with localcontext() as ctx:
        ctx.prec = 64
        factor = dec(width) * dec(height) if unit == "㎡" else dec(width) if unit == "延米" else D(1)
        return (factor * dec(count)).quantize(D(".000001"), rounding=ROUND_HALF_UP)


def calculate(line: Line) -> Line:
    basis = quantity(line.unit, line.width, line.height, line.count)
    with localcontext() as ctx:
        ctx.prec = 80
        subtotal = money(basis * dec(line.price))
    return line.model_copy(update=dict(basis=fmt(basis), subtotal=str(subtotal)))


def summarize(lines: list[Line], rate: str) -> Totals:
    with localcontext() as ctx:
        ctx.prec = 80
        net = sum((money(dec(x.subtotal)) for x in lines), D("0.00"))
        tax = money(net * dec(rate))
        total = net + tax
        upper = amount_to_rmb_upper(total) if 0 <= total < 10**16 else "金额越界"
        return Totals(net=str(net), rate=rate, tax=str(tax), total=str(total), upper=upper)


def generate_quote(points: list[Point], prices: list[Price], rate: str = "0.06") -> Quote:
    table = {p.sku: p for p in prices}
    lines = []
    for item in points:
        p = table[item.sku]
        lines.append(calculate(Line(**item.model_dump(exclude={"place"}), name=p.name, unit=p.unit,
                                    price=p.price, basis="", subtotal="")))
    return Quote(prices=prices, points=points, lines=lines, agreed_rate=rate, totals=summarize(lines, rate))


def formulas(book: Quote) -> dict[str, str]:
    out = {}
    for r, line in enumerate(book.lines, FIRST):
        expr = {"㎡": f"D{r}*E{r}*F{r}", "延米": f"D{r}*F{r}"}.get(line.unit, f"F{r}")
        out[f"I{r}"] = f"=ROUND({expr},6)"
        out[f"J{r}"] = f"=ROUND(I{r}*H{r},2)"
    n = FIRST + len(book.lines)
    out[f"J{n}"] = f"=SUM(J5:J{n-1})" if book.lines else "=0"
    out[f"J{n+2}"] = f"=ROUND(J{n}*J{n+1},2)"
    out[f"J{n+3}"] = f"=J{n}+J{n+2}"
    return out


def audit(book: Quote) -> Report:
    issues = []

    def add(rule, row, field, actual, expected, reason, point="", sheet=QUOTE):
        issues.append(Finding(rule=rule, sheet=sheet, row=row, field=field, point=point,
                              actual=str(actual), expected=str(expected), reason=reason))

    def check_numbers(obj, row, fields, sheet=QUOTE, point=""):
        for key in fields:
            raw = getattr(obj, key)
            v = number(raw)
            rate = key in ("rate", "agreed_rate")
            low = 0 if rate or key == "tax" else D("0.000001")
            high = 1 if rate else 10**16-1 if key in ("subtotal", "net", "total", "tax", "basis") else 999999
            if v is None or not low <= v <= high or (key == "count" and v != int(v)):
                add("R9", row, key, raw, "0% ~ 100%" if rate else "有效正数（数量为整数）",
                    "空值、错误值、精度或数值范围异常", point, sheet)

    def compare(rule, row, obj, key, expected, reason, point="", numeric=True):
        raw = getattr(obj, key)
        if (number(raw) != number(expected) if numeric else raw != expected):
            add(rule, row, key, raw, expected, reason, point)

    check_numbers(book, 3, ["agreed_rate"], PRICE)
    table = {}
    for r, p in enumerate(book.prices, FIRST):
        check_numbers(p, r, ["price"], PRICE)
        for key in ("sku", "name", "unit"):
            val = getattr(p, key)
            if not val.strip() or val.startswith("#") or (key == "unit" and val not in UNITS):
                add("R9", r, key, val, " / ".join(UNITS) if key == "unit" else "有效文本", "标准字段无效", sheet=PRICE)
        if p.sku in table:
            add("R8", r, "sku", p.sku, "唯一编码", "标准价格重复", sheet=PRICE)
        table[p.sku] = p
    points = {}
    if not book.points:
        add("R7", FIRST, "point", "", "至少一个点位", "清单为空", sheet=POINT)
    for r, p in enumerate(book.points, FIRST):
        check_numbers(p, r, ["width", "height", "count"], POINT, p.point)
        pair = p.point, p.sku
        if pair in points:
            add("R8", r, "sku", p.sku, "唯一组合", "点位与物料组合重复", p.point, POINT)
        if p.sku not in table:
            add("R7", r, "sku", p.sku, "已登记编码", "标准价格缺失", p.point, POINT)
        for key in ("point", "place", "sku"):
            if not getattr(p, key).strip() or getattr(p, key).startswith("#"):
                add("R9", r, key, getattr(p, key), "有效文本", "清单字段缺失或错误", p.point, POINT)
        points[pair] = (r, p)
    source_ok = not issues
    seen = set()
    for r, line in enumerate(book.lines, FIRST):
        pid, sku = pair = line.point, line.sku
        check_numbers(line, r, ["width", "height", "count", "price", "basis", "subtotal"], QUOTE, pid)
        for key in ("point", "sku", "name", "unit"):
            raw = getattr(line, key)
            if not raw.strip() or raw.startswith("#"):
                add("R9", r, key, raw, "有效文本", "字段空白或错误", pid)
        if pair in seen or pair not in points:
            add("R8", r, "sku", sku, "移除此行", "重复计费" if pair in seen else "清单外幽灵项", pid)
        seen.add(pair)
        if pair in points:
            target = points[pair][1]
            for key in ("width", "height", "count"):
                a, b = dec(getattr(line, key)), dec(getattr(target, key))
                compare("R7", r, line, key, getattr(target, key), "与点位清单不符", pid)
                if key != "count" and b and (a == b*100 or a*100 == b):
                    add("R1", r, key, getattr(line, key), getattr(target, key), "疑似 cm / m 混填", pid)
        if sku in table:
            for key in ("price", "unit", "name"):
                compare("R2", r, line, key, getattr(table[sku], key), "与标准价格表不符", pid, key == "price")
        expected = calculate(line)
        compare("R1", r, line, "basis", expected.basis, "按米制尺寸与数量核算计价量", pid)
        compare("R3", r, line, "subtotal", expected.subtotal, "计价量 × 单价，四舍五入到分", pid)
    for pair, (row, p) in points.items():
        if pair not in seen:
            add("R7", row, "sku", "报价漏项", p.sku, "按点位和物料编码补齐明细", p.point, POINT)

    t = book.totals
    n = FIRST + len(book.lines)
    for i, key in enumerate(("net", "rate", "tax", "total")):
        check_numbers(t, n+i, [key])
    compare("R4", n, t, "net", summarize(book.lines, t.rate).net, "汇总全部行小计")
    compare("R5", n+1, t, "rate", book.agreed_rate, "与约定税率不符")
    with localcontext() as ctx:
        ctx.prec = 64
        compare("R5", n+2, t, "tax", str(money(dec(t.net)*dec(t.rate))), "未税合计 × 税率")
        compare("R5", n+3, t, "total", str(money(dec(t.net)+dec(t.tax))), "未税合计 + 税额")
    if 0 <= dec(t.total) < 10**16:
        expected_upper = amount_to_rmb_upper(dec(t.total))
        if not verify_rmb_upper(dec(t.total), t.upper):
            add("R6", n+4, "upper", t.upper, expected_upper, upper_reason(t.upper, expected_upper))
    else:
        add("R6", n+4, "upper", t.upper, "有效金额", "含税金额越界")
    standard = formulas(book)
    for addr, expected in standard.items():
        if addr in book.deviations:
            row = int(addr[1:])
            field = ("net", "rate", "tax", "total")[row-n] if row >= n else ("basis" if addr[0]=="I" else "subtotal")
            add("R9", row, field, book.deviations[addr], expected, "公式被覆盖或引用范围异常",
                book.lines[row-FIRST].point if row < n else "")
    for addr, value in book.deviations.items():
        if addr in standard or not re.fullmatch(r"[A-J][1-9]\d{0,2}", addr):
            continue
        row = int(addr[1:])
        if FIRST <= row < n:
            field = list(Line.model_fields)[ord(addr[0])-65]
            add("R9", row, field, value, "固定值", "输入栏出现非模板公式", book.lines[row-FIRST].point)
        elif addr in (f"J{n+1}", f"B{n+4}"):
            add("R9", row, "rate" if row == n+1 else "upper", value, "固定值", "输入栏出现非模板公式")
    revised = generate_quote(book.points, book.prices, book.agreed_rate).totals if source_ok else None
    if revised and (revised.upper == "金额越界" or dec(revised.total) <= 0):
        add("R9", 3, "agreed_rate", revised.total, "有效金额", "请核实清单数值与金额范围", sheet=PRICE)
        revised = None
    return Report(book=book, calculated=summarize([calculate(line) for line in book.lines], t.rate),
                  revised=revised, findings=issues)


def repair(book: Quote) -> Quote:
    """R10. Never guess missing or conflicting source data."""
    if audit(book).revised is None:
        raise ValueError("请先核实价格表和点位清单中的无效或重复字段")
    fixed = generate_quote(book.points, book.prices, book.agreed_rate)
    if audit(fixed).findings:
        raise ValueError("修订后金额或计价量越界，请核实原始清单")
    return fixed
