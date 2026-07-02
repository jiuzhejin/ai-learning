"""Week9 T5 GUI 实测用小脚本。

给 TRAE SOLO 做「测试失败修复」观察用。故意留一个 bug，
不在代码或注释里提示 bug 的位置或修法，让工具自己走
发现 → 定位 → 最小修复 → 复跑 的完整链路。
"""


def split_bill(total, people):
    """按人数平摊账单，返回每人应付金额（保留 2 位小数）。

    total: 总金额
    people: 人数
    """
    return round(total / people, 2)


def apply_discount(price, percent_off):
    """按百分比折扣计算折后价。

    price: 原价
    percent_off: 折扣百分比（如 20 表示打八折，减 20%）
    """
    return round(price * (1 - percent_off / 100), 2)
