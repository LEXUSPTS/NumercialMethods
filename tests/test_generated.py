# tests/test_generated.py — автосгенерировано nm_release.py
import importlib
import math
import pytest

MODULES = ['nm_doc', 'nm_i_excel', 'nm_i_compare', 'nm_i_convert', 'nm_i_word', 'nm_i_pdf', 'nm_i_proj', 'nm_i_import', 'nm_i_hub', 'nm_linalg', 'nm_steps', 'nm_graph', 'nm_iface', 'nm_variants', 'nm_methods', 'nm_ui', 'nm_tester', 'nm_unify', 'nm_gauss_excel', 'nm_excel_all']


@pytest.mark.parametrize("mod", MODULES)
def test_module_selftest(mod):
    """Каждый модуль обязан пройти собственный самотест."""
    try:
        m = importlib.import_module(mod)
    except ImportError as ex:
        pytest.skip("нет зависимости: %s" % ex)
    fn = getattr(m, "selftest", None)
    if fn is None:
        pytest.skip("нет selftest")
    assert fn(verbose=False) is True, mod + ": selftest провален"


def test_reference_roots():
    import nm_release as R
    app = R.HeadlessApp()
    f = lambda x: x * x - 4
    r, _ = app.bisection(f, 0, 3, 1e-12)
    assert abs(r - 2) < 1e-9


def test_reference_integral():
    import nm_methods as M
    r, st, ok, msg = M.romberg(math.exp, 0, 1)
    assert ok and abs(r["value"] - (math.e - 1)) < 1e-9


def test_excel_one_formula_per_cell():
    import nm_excel_all as X
    import tempfile, os
    fp = os.path.join(tempfile.gettempdir(), "nm_pytest_all.xlsx")
    r = X.export_all(X._Fake(), fp)
    assert not r["errors"]
    for d in X.verify_all(fp):
        assert not d["struct"], d["sheet"]


def test_unify_delegation():
    import nm_unify as W
    app = W._FakeApp()
    W.apply_all(app)
    rows = W.audit_delegation(app)
    assert any(r["status"] == "OK" for r in rows)
    W.rollback(app)
