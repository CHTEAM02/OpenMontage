"""KPIGrid's count-up shows each value at the precision it was written with."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

FORMAT = Path(__file__).resolve().parents[2] / "remotion-composer/src/components/charts/format.ts"
# Where remotion's spring() settles for KPIGrid's two configs: just under 1.
SPRING_ENDS = (0.9999999999999998, 0.9999999999999999)


def _node(imports: str, expression: str) -> list:
    """Run the production formatter in Node, not a copy of it."""
    node = shutil.which("node")
    if not node:
        pytest.skip("Node unavailable")
    script = (
        f"import {{ {imports} }} from {json.dumps(FORMAT.as_uri())};"
        f"console.log(JSON.stringify({expression}));"
    )
    proc = subprocess.run(
        [node, "--experimental-strip-types", "--no-warnings", "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0 and "bad option" in proc.stderr:
        pytest.skip("This Node cannot strip TypeScript types")
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def _format(calls: list[tuple[float, float]]) -> list[str]:
    return _node("formatKpiValue", f"{json.dumps(calls)}.map(([t, p]) => formatKpiValue(t, p))")


@pytest.mark.parametrize(
    "target, shown",
    [
        (12.5, "12.5"),
        (1.76, "1.76"),
        (0.72, "0.72"),
        (0.4, "0.4"),
        (42, "42"),
        (14_000, "14.0K"),
        (2_500_000, "2.5M"),
    ],
)
def test_final_value_keeps_its_precision(target, shown) -> None:
    assert _format([(target, end) for end in SPRING_ENDS] + [(target, 1)]) == [shown] * 3


def test_count_up_keeps_the_target_digits_and_scale() -> None:
    assert _format([(1.76, 0), (1.76, 0.5), (14_000, 0.5), (2_500_000, 0.5)]) == [
        "0.00", "0.88", "7.0K", "1.3M",
    ]


@pytest.mark.parametrize(
    "metric, shown",
    [
        ({"value": 10_700, "suffix": "원"}, "10,700"),
        ({"value": 2_236_300, "prefix": "₩"}, "2,236,300"),
        ({"value": 10_700, "suffix": "원", "compact": True}, "10.7K"),
        ({"value": 10_700, "compact": False}, "10,700"),
        ({"value": 1_234.5, "compact": False}, "1,234.5"),
        ({"value": 10_700}, "10.7K"),
        ({"value": 10_700, "prefix": "$"}, "10.7K"),
    ],
)
def test_won_and_non_compact_values_keep_full_digits(metric, shown) -> None:
    assert _node(
        "formatKpiValue, usesCompactKpi",
        f"[{json.dumps(metric)}].map((m) => formatKpiValue(m.value, {SPRING_ENDS[0]}, usesCompactKpi(m)))",
    ) == [shown]


def test_long_full_digit_values_shrink_to_fit_the_card() -> None:
    short, long = _node(
        "fitKpiFontSize", '["10,700원", "1,234,567,000원"].map((text) => fitKpiFontSize(text, 361, 56))'
    )
    assert short == 56
    assert 24 <= long < 56


def test_rendered_card_shows_the_decimals(tmp_path) -> None:
    """12.5, 1.76 and 0.72 used to render exactly like 12, 2 and 1."""
    image = pytest.importorskip("PIL.Image")
    chops = pytest.importorskip("PIL.ImageChops")
    composer = FORMAT.parents[3]
    if not (shutil.which("npx") and (composer / "node_modules").exists()):
        pytest.skip("Remotion is not installed")
    bundle = tmp_path / "bundle"
    subprocess.run(
        ["npx", "remotion", "bundle", "src/index.tsx", f"--out-dir={bundle}", "--log=error"],
        cwd=composer, check=True, capture_output=True,
    )

    def still(values: list[float]):
        cut = {
            "id": "k", "in_seconds": 0, "out_seconds": 6, "type": "kpi_grid", "title": "KPI",
            "chartData": [{"label": f"M{i}", "value": v} for i, v in enumerate(values)],
        }
        props = tmp_path / "props.json"
        props.write_text(json.dumps({"cuts": [cut], "theme": "clean-professional"}))
        png = tmp_path / f"{len(list(tmp_path.glob('*.png')))}.png"
        subprocess.run(
            ["npx", "remotion", "still", str(bundle), "Explainer", str(png), f"--props={props}",
             "--frame=120", "--log=error"],
            cwd=composer, check=True, capture_output=True,
        )
        return image.open(png).convert("RGB")

    assert chops.difference(still([12.5, 1.76, 0.72]), still([12, 2, 1])).getbbox() is not None
