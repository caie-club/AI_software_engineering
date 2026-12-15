"""生成固定的 300 行 × 5 列虚构订单样例 Excel。"""
from __future__ import annotations

import random
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook

SEED = 20261215
ROW_COUNT = 300
SHEET_NAME = "订单数据"
HEADERS = ["订单编号", "客户名称", "产品名称", "数量", "金额"]

CUSTOMERS = [f"虚构客户{i:02d}" for i in range(1, 11)]

PRODUCTS = [
    ("标准版软件许可", Decimal("1280.00")),
    ("高级版软件许可", Decimal("2980.00")),
    ("运维服务包", Decimal("600.00")),
    ("数据接口模块", Decimal("4500.00")),
    ("培训服务", Decimal("1500.00")),
    ("定制开发服务", Decimal("8800.00")),
]


def generate_rows() -> list[list[object]]:
    """按固定种子生成 300 行虚构订单数据。"""
    rng = random.Random(SEED)
    rows: list[list[object]] = []
    for i in range(1, ROW_COUNT + 1):
        order_id = f"ORD{i:04d}"
        customer = rng.choice(CUSTOMERS)
        product_name, unit_price = rng.choice(PRODUCTS)
        quantity = rng.randint(1, 20)
        amount = unit_price * quantity
        rows.append(
            [
                order_id,
                customer,
                product_name,
                quantity,
                float(amount.quantize(Decimal("0.01"))),
            ]
        )
    return rows


def write_sample_workbook(path: Path) -> Path:
    """写出样例工作簿（单工作表）。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = SHEET_NAME
    ws.append(HEADERS)
    for row in generate_rows():
        ws.append(row)
    wb.save(path)
    wb.close()
    return path


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    out = root / "data" / "订单数据_300行.xlsx"
    write_sample_workbook(out)
    print(f"已生成样例数据: {out} ({ROW_COUNT} 行 × {len(HEADERS)} 列)")


if __name__ == "__main__":
    main()
