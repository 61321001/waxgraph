"""Tests for the unbounded SOM grid and the zoomable/pan-able HTML map."""
from __future__ import annotations

import os
import tempfile
import unittest

from waxgraph import cartography, probe, topology

HERE = os.path.dirname(os.path.abspath(__file__))
DEMO = os.path.join(HERE, "..", "examples", "demo-vault")


class TestSomGridView(unittest.TestCase):
    def test_small_vaults_unchanged(self):
        self.assertEqual(topology.choose_som_grid(10), (4, 5))
        self.assertEqual(topology.choose_som_grid(72), (5, 7))
        self.assertEqual(topology.choose_som_grid(200), (8, 10))
        self.assertEqual(topology.choose_som_grid(900), (11, 13))

    def test_grid_keeps_growing_after_900(self):
        cells = lambda n: (lambda rc: rc[0] * rc[1])(topology.choose_som_grid(n))
        self.assertGreater(cells(901), cells(900))
        self.assertGreater(cells(1000), cells(900))
        self.assertGreater(cells(10000), cells(1000))
        self.assertGreater(cells(100000), cells(10000))
        self.assertGreater(cells(10000), 14 * 16)   # no fixed 14x16 cap

    def test_density_stays_reasonable(self):
        for n in (901, 1480, 5000, 10000, 100000):
            r, c = topology.choose_som_grid(n)
            self.assertGreater(c, r)          # wide landscape, same family as before
            density = n / (r * c)
            self.assertTrue(4.0 <= density <= 6.5, (n, r, c, density))


class TestZoomableMapHtml(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        docs, V, emeta = probe.load(DEMO)
        cls.analysis = topology.analyze_vault(docs, V, emeta)
        cls.td = tempfile.mkdtemp(prefix="waxgraph_map_")
        cls.path = os.path.join(cls.td, "honeycomb_map.html")
        cartography.write_honeycomb_html(cls.analysis, cls.path)
        with open(cls.path, encoding="utf-8") as f:
            cls.html = f.read()

    @classmethod
    def tearDownClass(cls):
        import shutil
        shutil.rmtree(cls.td, ignore_errors=True)

    def test_zoom_ui_is_present(self):
        for needle in ('id="mapStage"', 'id="mapCanvas"', 'id="zoomCtl"', 'id="zIn"', 'id="zOut"',
                       'id="zFit"', 'id="zPct"'):
            self.assertIn(needle, self.html)
        for needle in ('wheel', 'pointerdown', 'pointermove', 'pointerup', 'resetView', 'zoomAt',
                       'transform-origin', 'Drag to pan', 'Scroll or +/− to zoom'):
            self.assertIn(needle, self.html)

    def test_svg_stays_inline_and_analysis_injected(self):
        self.assertNotIn("__ANALYSIS__", self.html)
        self.assertIn('<svg id="map"', self.html)
        self.assertEqual(self.analysis["meta"]["rows"] * self.analysis["meta"]["cols"], 35)

    def test_chinese_default_with_language_toggle(self):
        self.assertIn('<html lang="zh-CN">', self.html)
        self.assertIn('<title>WaxGraph · 知识地图</title>', self.html)
        self.assertIn('id="langBtn"', self.html)
        self.assertIn("data-i18n=\"layerRealm\" data-i18n-title=\"layerRealmTip\">主题领域</button>", self.html)
        self.assertIn('placeholder="搜索标题或文件夹…"', self.html)
        self.assertIn("legendRealms: '自动整理出的主题领域（共 {n} 个）'", self.html)
        self.assertIn("tabCell: '格子'", self.html)
        self.assertIn("legendCurv: '连接松紧（蓝 = 跨主题连接，红 = 内容重复抱团）'", self.html)
        self.assertIn("langButton: 'English'", self.html)
        self.assertIn("langButton: '中文'", self.html)
        self.assertIn("function setLang(l) {", self.html)
        self.assertIn("localStorage.setItem('wg_lang', lang)", self.html)
        self.assertIn("document.documentElement.lang = lang === 'zh' ? 'zh-CN' : 'en'", self.html)

    def test_click_and_keyboard_interactions_are_wired(self):
        for needle in ("legendFocus", "data-realm=", "data-ring=", "close-cell", "resetInteraction",
                       "centerCell", "neighborCell", "focusCellElement", "aria-expanded", "glide",
                       "ev.key === 'Escape'", "ev.key === '/'", "t('clearSel')", "locateHint"):
            self.assertIn(needle, self.html)
        self.assertIn("legendClickHint: '点击图例可突出对应格子，再点一次取消'", self.html)
        self.assertIn("clearSel: '取消选择'", self.html)

    def test_crisp_rendering_and_low_clutter_at_overview(self):
        self.assertNotIn("will-change:transform", self.html)
        self.assertIn("Math.round(view.x * dpr) / dpr", self.html)
        self.assertIn("if (layer === 'realm' && S >= 30)", self.html)
        self.assertIn("legendActive", self.html)
        self.assertIn("filterActive:", self.html)
        self.assertIn("#mapWrap{position:relative;padding:8px 10px 12px;background:#fbfaf7", self.html)


if __name__ == "__main__":
    unittest.main()
