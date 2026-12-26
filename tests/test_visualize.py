"""Phase 5 可视化单元测试。"""
import json

from scripts.visualize import (
    ANALYSIS_DIR,
    BEHAVIOR_NAMES,
    RFM_DIR,
    SEGMENT_LABEL_OFFSETS,
    SEGMENT_ORDER,
    SEGMENT_SHORT,
    pct,
    render_all,
)


def test_pct_format():
    assert pct(0.133286) == "13.3%"
    assert pct(0.0) == "0.0%"
    assert pct(1.0) == "100.0%"


def test_labels_complete():
    assert list(BEHAVIOR_NAMES) == ["pv", "fav", "cart", "buy"]
    assert len(SEGMENT_ORDER) == 8 and len(set(SEGMENT_ORDER)) == 8
    assert set(SEGMENT_SHORT) == set(SEGMENT_ORDER)
    assert set(SEGMENT_LABEL_OFFSETS) == set(SEGMENT_ORDER)


def test_render_all_generates_figures(tmp_path):
    paths = render_all(ANALYSIS_DIR, RFM_DIR, tmp_path)
    assert len(paths) == 10
    for path in paths:
        assert path.exists()
        assert path.stat().st_size > 5_000, f"{path.name} 体积过小，可能渲染失败"
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert len(manifest["figures"]) == 10
    assert manifest["figures"][0]["file"] == "01_behavior_distribution.png"
