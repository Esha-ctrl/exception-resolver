from erp.seed_data import ANCHOR_DATE, HORIZON_DAYS, build_seed


def test_seed_is_deterministic():
    assert build_seed().model_dump_json() == build_seed().model_dump_json()


def test_seed_matches_brief():
    s = build_seed()
    assert len(s.products) == 30 and len(s.vendors) == 8 and len(s.customers) == 12
    costs = [p.unit_cost for p in s.products]
    assert min(costs) >= 5 and max(costs) <= 800
    assert {p.velocity for p in s.products} == {"fast", "slow"}
    for po in s.purchase_orders:
        assert 0 < (po.expected_date - ANCHOR_DATE).days <= HORIZON_DAYS
    for so in s.sales_orders:
        assert 0 < (so.commitment_date - ANCHOR_DATE).days <= HORIZON_DAYS


def test_every_product_has_two_distinct_vendors():
    for p in build_seed().products:
        refs = [sup.vendor_ref for sup in p.suppliers]
        assert len(refs) == 2 and len(set(refs)) == 2
