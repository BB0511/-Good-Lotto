import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import fetch_store_coordinates as geo


class FakeResponse:
    def __init__(self, value): self.value = value
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self): return json.dumps(self.value).encode("utf-8")


class CoordinateTests(unittest.TestCase):
    def test_fetch_round_validates_round_and_coordinates(self):
        payload = {"round": 1252, "stores": [
            {"id": "1", "name": "테스트점", "address": "충북 괴산군", "lat": 36.8, "lng": 127.8},
            {"id": "2", "name": "좌표오류", "address": "주소", "lat": "", "lng": ""},
        ]}
        result = geo.fetch_round(1252, opener=lambda *a, **k: FakeResponse(payload))
        self.assertEqual(len(result["stores"]), 1)
        self.assertEqual(result["stores"][0]["lat"], 36.8)

    def test_fetch_round_rejects_mismatched_round(self):
        with self.assertRaises(ValueError):
            geo.fetch_round(1252, opener=lambda *a, **k: FakeResponse({"round": 1251, "stores": []}))

    def test_run_enriches_only_exact_round_name_address(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            snap = {"aggregate": {"1252": {"충북": 1}}, "details": [
                {"round": 1252, "name": "테스트 점", "address": "충북 괴산군", "mode": "자동"},
                {"round": 1252, "name": "다른 점", "address": "충북 괴산군", "mode": "수동"},
            ]}
            (root / "stores_snapshot.json").write_text(json.dumps(snap, ensure_ascii=False), encoding="utf-8")
            (root / "stores_detail.json").write_text(json.dumps(snap["details"], ensure_ascii=False), encoding="utf-8")
            def fake_fetch(r):
                return {"round": r, "stores": [{"name": "테스트점", "address": "충북 괴산군", "lat": 36.8, "lng": 127.8}]}
            with patch.object(geo, "ROOT", root), patch.object(geo, "SNAPSHOT", root / "stores_snapshot.json"), patch.object(geo, "DETAIL", root / "stores_detail.json"), patch.object(geo, "OUT", root / "stores_geo.json"):
                geo.run(max_rounds=5, delay=0, fetcher=fake_fetch)
            saved = json.loads((root / "stores_snapshot.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["details"][0]["lat"], 36.8)
            self.assertNotIn("lat", saved["details"][1])
            cache = json.loads((root / "stores_geo.json").read_text(encoding="utf-8"))
            self.assertIn("1252", cache["rounds"])


if __name__ == "__main__": unittest.main()
