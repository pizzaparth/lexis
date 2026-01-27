import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from lexis.data import DataError, Dataset, fit_scaling, folds, load_table, make_split
from lexis.data.library import EQUATIONS, SYSTEMS
from lexis.data.table import split_header
from lexis.expr import evaluate, parse


def write(tmp_path, text, name="d.csv"):
    path = tmp_path / name
    path.write_text(text)
    return path


def table(n, seed=0):
    rng = np.random.default_rng(seed)
    return Dataset({"a": rng.normal(size=n), "b": rng.normal(size=n), "y": rng.normal(size=n)},
                   ("a", "b"), "y")  # fmt: skip


def test_header_units_and_cleaning(tmp_path):
    path = write(
        tmp_path,
        "# a comment\nlength [m],period (s),site\n"
        "1,2,p\n2,,q\n3,inf,r\n4,4,s\n4,4,s\n5,5,t\n6,6,u\n",
    )
    data = load_table(path, "period", duplicates="drop")
    assert data.inputs == ("length",)
    assert data.units == {"length": "m", "period": "s"}
    c = data.cleaning
    assert (c.rows_read, c.missing, c.non_finite, c.duplicates, c.rows_kept) == (7, 1, 1, 1, 4)
    assert "4 of 7 rows kept" in c.summary()


def test_uncertainty_becomes_weights(tmp_path):
    data = load_table(write(tmp_path, "x,y,s\n1,1,1\n2,2,1\n3,3,2\n4,4,2\n"), "y", uncertainty="s")
    assert data.inputs == ("x",)
    assert data.weights[0] == pytest.approx(4 * data.weights[2])


@pytest.mark.parametrize(
    ("text", "kwargs", "message"),
    [
        ("x,y\n1,2\n", {}, "at least 4"),
        ("x,y\n1,2\n1,2\n1,2\n1,oops\n", {}, "row 4 holds 'oops'"),
        ("x,z\n1,2\n", {}, "no column 'y'"),
        ("x,y\n1,\n1,2\n", {"missing": "error"}, "missing values"),
        ("name,y\na,1\nb,2\n", {}, "no numeric input"),
        ("", {}, "cannot read"),
    ],
)
def test_bad_tables_explain_themselves(tmp_path, text, kwargs, message):
    with pytest.raises(DataError, match=message):
        load_table(write(tmp_path, text), "y", **kwargs)


def test_tsv_and_names(tmp_path):
    data = load_table(write(tmp_path, "x\ty\n1\t1\n2\t2\n3\t3\n4\t4\n", "d.tsv"), "y")
    assert len(data) == 4
    assert split_header("semi-major axis [AU]") == ("semi_major_axis", "AU")
    assert split_header("2nd")[0] == "x_2nd"


@given(st.integers(5, 300), st.sampled_from(["random", "extrapolate", "time"]), st.integers(0, 99))
def test_splits_partition_the_rows(n, kind, seed):
    split = make_split(table(n), kind, seed=seed)
    joined = np.concatenate([split.train, split.validation, split.test])
    assert sorted(joined) == list(range(n))
    assert len(split.test) >= 1


def test_extrapolation_holds_out_the_edges():
    data = Dataset({"x": np.arange(100.0), "y": np.arange(100.0)}, ("x",), "y")
    split = make_split(data, "extrapolate")
    inside = data.y[np.concatenate([split.train, split.validation])]
    assert data.y[split.test].min() < inside.min()
    assert data.y[split.test].max() > inside.max()


def test_folds_cover_once():
    pairs = folds(17, 5, seed=1)
    assert sorted(np.concatenate([held for _, held in pairs])) == list(range(17))
    assert all(not set(a) & set(b) for a, b in pairs)


@given(st.floats(-12, 12), st.floats(-12, 12))
def test_scaling_round_trips(px, py):
    rng = np.random.default_rng(0)
    raw = {"x": rng.uniform(1, 2, 20) * 10**px, "y": rng.uniform(1, 2, 20) * 10**py}
    scaling = fit_scaling(raw, "y")
    back = scaling.undo(scaling.apply(raw))
    for name in raw:
        np.testing.assert_allclose(back[name], raw[name], rtol=1e-12)


def test_scaled_equation_is_restored_in_original_units():
    raw = {"x": np.linspace(1, 2, 20) * 1e9}
    raw["y"] = 3e-7 * raw["x"] ** 2
    scaling = fit_scaling(raw, "y")
    scaled = scaling.apply(raw)
    k = float(scaled["y"][0] / scaled["x"][0] ** 2)
    found = scaling.restore(parse(f"{k!r}*x^2"))
    np.testing.assert_allclose(evaluate(found, {"x": raw["x"]}), raw["y"], rtol=1e-12)


def test_library_samples():
    assert len(EQUATIONS) == 25
    for eq in EQUATIONS.values():
        data = eq.sample(50, noise=0.01, seed=3)
        assert np.isfinite(data.y).all()
        assert set(eq.units) == {eq.target, *eq.ranges}
        assert eq.sample(50, 0.01, 3).fingerprint() == data.fingerprint()
    for system in SYSTEMS.values():
        assert all(np.isfinite(v).all() for v in system.sample(100).values())
