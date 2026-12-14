from cart import total, with_tax


def test_total_adds_every_price() -> None:
    assert total([250, 100]) == 350


def test_with_tax_rounds_to_whole_cents() -> None:
    assert with_tax(999, 0.08) == 1079
