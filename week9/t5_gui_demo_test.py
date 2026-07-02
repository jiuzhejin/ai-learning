"""t5_gui_demo 的测试。运行：python -m pytest week9/t5_gui_demo_test.py -v"""

from t5_gui_demo import apply_discount, split_bill


def test_split_bill_even():
    # 300 元 3 人平摊，每人 100
    assert split_bill(300, 3) == 100.00


def test_split_bill_two():
    # 50 元 2 人平摊，每人 25
    assert split_bill(50, 2) == 25.00


def test_apply_discount_20_percent():
    # 100 元打八折（减 20%）= 80
    assert apply_discount(100, 20) == 80.00


def test_apply_discount_zero():
    # 无折扣，价格不变
    assert apply_discount(59.9, 0) == 59.90
