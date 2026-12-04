import io
import json
import tempfile
import unittest
from pathlib import Path
from fetch_official_winning_stores import fetch_round_rank, complete_rounds, run


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self):
        return self.payload


class OfficialWinningStoreTests(unittest.TestCase):
    def test_normalizes_official_fields(self):
        payload = {
            "data": {
                "total": 1,
                "list": [{
                    "shpNm": "테스트복권방", "shpAddr": "서울 강북구 덕릉로 140",
                    "region": "서울", "atmtPsvYn": "Q", "atmtPsvYnTxt": "자동",
                    "ltShpId": "12345678", "wnShpRnk": 1, "shpLat": 37.6, "shpLot": 127.0
                }]
            }
        }
        rows = fetch_round_rank(1227, 1, opener=lambda req, timeout: FakeResponse(json.dumps(payload).encode()))
        self.assertEqual(rows[0]["rank"], 1)
        self.assertEqual(rows[0]["mode"], "자동")
        self.assertEqual(rows[0]["lat"], 37.6)

    def test_rejects_partial_api_response(self):
        payload = {"data": {"total": 2, "list": [{"shpNm": "가게", "shpAddr": "서울", "wnShpRnk": 1}]}}
        with self.assertRaises(RuntimeError):
            fetch_round_rank(1227, 1, opener=lambda req, timeout: FakeResponse(json.dumps(payload).encode()))

    def test_complete_round_requires_both_ranks(self):
        self.assertEqual(complete_rounds({"262": {"1": [], "2": [], "complete": True}, "263": {"1": [], "complete": False}}), {262})

    def test_incremental_batch_writes_verified_snapshot(self):
        with tempfile.TemporaryDirectory() as folder:
            legacy = Path(folder) / "legacy.json"
            output = Path(folder) / "official.json"
            legacy.write_text(json.dumps({"aggregate": {"262": {"서울": 1}, "263": {"경기": 1}}}), encoding="utf-8")
            calls = []
            def fake(round_no, rank):
                calls.append((round_no, rank))
                return [{"round": round_no, "rank": rank, "name": "가게", "address": "서울 테스트로", "sido": "서울", "online": False}]
            payload = run(batch_size=1, delay=0, fetcher=fake, legacy_path=legacy, output_path=output)
            self.assertEqual(len(calls), 2)
            self.assertFalse(payload["coverageComplete"])
            self.assertEqual(payload["coverageMissingCount"], 1)
            self.assertTrue(output.exists())


if __name__ == "__main__":
    unittest.main()
