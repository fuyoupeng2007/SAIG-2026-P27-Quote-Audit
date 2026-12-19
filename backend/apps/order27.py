from html import escape
from pathlib import Path
from decimal import Decimal as D
from fastapi import APIRouter, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, Response

from ..engines.quote_engine import (Price, Point, Quote, NOTICE, generate_quote, audit, repair,
                                    summarize, calculate, amount_to_rmb_upper, fmt, dec, number)
from ..engines.excel import export_xlsx, import_xlsx

router = APIRouter(prefix="/api/27")
FILES = ["示例报价单_正确基准版.xlsx", "示例报价单_含5处典型错漏演练版.xlsx"]


def baseline():
    prices = [Price(sku=f"M{i:02}", name=name, unit=unit, price=price)
              for i,(name,unit,price) in enumerate([
        ("桁架喷绘背景", "㎡", "85"), ("迎宾花艺", "套", "368"),
        ("写真裱板", "㎡", "68"), ("桌围布置", "延米", "36"),
        ("亚克力桌牌", "件", "28.50"), ("防滑地贴", "㎡", "56"),
        ("指引立牌", "套", "168"), ("灯带安装", "延米", "42.50"),
        ("定制手举牌", "件", "23"), ("舞台地毯", "㎡", "32")
    ], 1)]
    points = [Point(point=f"P{i:02}", place=place, sku=f"M{sku:02}", width=str(w), height=str(h), count=str(q))
              for i,place,sku,w,h,q in [
        (1,"入口门厅",1,5,3,1), (1,"入口门厅",2,1,1,2),
        (2,"签到处",3,"2.4","1.2",2), (2,"签到处",4,6,1,1),
        (3,"嘉宾席",5,1,1,18), (4,"一楼连廊",6,"0.8","0.4",12),
        (5,"电梯厅",7,1,1,3), (6,"主舞台",1,9,4,1),
        (6,"主舞台",10,10,5,1), (7,"侧台通道",8,"16.5",1,1),
        (8,"合影区",9,1,1,24), (9,"茶歇区",4,"4.5",1,2),
        (10,"互动展区",3,"1.2","2.4",4), (11,"出口",7,1,1,2),
        (12,"停车场",3,"1.5","0.9",3)
    ]]
    return generate_quote(points, prices)


def inject(book):
    q = repair(book)
    if len(q.lines) < 5:
        raise ValueError("至少需要五条明细")
    q.lines[0].count = str(int(q.lines[0].count)+1)
    q.lines[1].price = fmt(dec(q.lines[1].price)+17)
    del q.lines[3]
    q.lines = [calculate(line) for line in q.lines]
    q.totals = summarize(q.lines, "0.03" if dec(q.agreed_rate) != D(".03") else "0.06")
    q.totals.upper = q.totals.upper.replace("元", "圆")
    return q


def payload(q):
    report = audit(q)
    total = number(q.totals.total)
    upper = amount_to_rmb_upper(total) if total is not None and 0 <= total < 10**16 else ""
    return {**report.model_dump(), "expected_upper":upper}


@router.get("/sample")
def example():
    return payload(baseline())


@router.post("/audit")
def check(book: Quote):
    return payload(book)


@router.post("/inject")
def simulate(book: Quote):
    return payload(inject(book))


@router.post("/repair")
def fix(book: Quote):
    return payload(repair(book))


@router.post("/upload")
async def upload(file: UploadFile):
    if not file.filename or not file.filename.lower().endswith(".xlsx"):
        raise HTTPException(400, "仅支持 .xlsx 文件")
    data = await file.read(3_000_001)
    if len(data)>3_000_000:
        raise HTTPException(413, "文件不得超过 3 MB")
    try:
        return payload(import_xlsx(data))
    except Exception as exc:
        raise HTTPException(400, "无法读取，请检查三表模板、字段、行数及文件完整性") from exc


def download(q, name):
    return Response(export_xlsx(q), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})


@router.get("/sample.xlsx")
def sample_xlsx(drill: bool = False):
    return download(inject(baseline()) if drill else baseline(), "drill" if drill else "sample")


@router.post("/repair.xlsx")
def revised(book: Quote):
    return download(repair(book), "revised")


@router.post("/print", response_class=HTMLResponse)
def printable(book: Quote, mask: bool=False):
    q = repair(book)
    def show(s):
        return "••••" if mask else escape(s)
    def amount(s):
        return show(f"{D(s):,.2f}")
    rows = "".join("<tr>"+"".join(f"<td>{v}</td>" for v in
            (show(l.point), show(l.name), show(l.width+" × "+l.height), show(l.count), show(l.unit),
             show(l.basis), show(l.price), amount(l.subtotal)))+"</tr>" for l in q.lines)
    t = q.totals
    return f"""<!doctype html><html lang="zh"><meta charset="utf-8"><title>正式报价单 · 修订预览</title>
    <style>@page{{size:A4;margin:13mm}}body{{font:14px 'Microsoft YaHei',sans-serif;margin:3%;color:#142f40}}
    p{{padding:10px;background:#fff1ec;color:#a33322;font-weight:bold}}table{{width:100%;border-collapse:collapse}}
    th,td{{text-align:right;padding:5px;border-bottom:1px solid #ccd9da}}th{{background:#edf5f5}}
    h3{{text-align:right}}tr{{break-inside:avoid}}footer{{border-top:2px solid #175e60;padding-top:16px;margin-top:30px}}
    </style><p>{NOTICE}</p><h1>活动物料正式报价单</h1>
    <h4>{'脱敏展示' if mask else '江岸区 · 蜂鸟创意'}　/　按标准清单修订　/　人民币（元）</h4>
    <table><thead><tr><th>点位</th><th>物料</th><th>规格 (m)</th><th>数量</th><th>单位</th>
    <th>计价量</th><th>单价</th><th>未税小计</th></tr></thead><tbody>{rows}</tbody></table>
    <h3>未税 ¥ {amount(t.net)}　 税率 {show(fmt(D(t.rate)*100))}%　 税额 ¥ {amount(t.tax)}</h3>
    <h3>含税总计 ¥ {amount(t.total)}　 {show(t.upper)}</h3>
    <footer>报价人 __________________　　　确认人 __________________　　　日期 ______________</footer></html>"""


if __name__ == "__main__":
    folder = Path(__file__).resolve().parents[2]/"deliverables"/"order-27"
    for name, q in zip(FILES, [baseline(), inject(baseline())]):
        data = export_xlsx(q)
        (folder/name).write_bytes(data)
        result = audit(import_xlsx(data))
        print(name, result.book.totals, len(result.findings), result.findings[:6])
