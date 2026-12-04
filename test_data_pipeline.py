import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import fetch_12_stores as partner
import stores
import update


class UpdateParserTests(unittest.TestCase):
    def test_normalize_valid_draw(self):
        row = {
            "ltEpsd": 1252,
            "tm1WnNo": 9, "tm2WnNo": 19, "tm3WnNo": 23,
            "tm4WnNo": 28, "tm5WnNo": 33, "tm6WnNo": 44,
            "bnsWnNo": 43,
        }
        round_no, numbers = update.normalize_row(row, 1252)
        self.assertEqual(round_no, 1252)
        self.assertEqual(numbers, [9, 19, 23, 28, 33, 44, 43])

    def test_reject_duplicate_numbers(self):
        row = {"ltEpsd": 1252, **{f"tm{i}WnNo": n for i, n in enumerate([1, 2, 3, 4, 5, 5], 1)}, "bnsWnNo": 6}
        with self.assertRaises(ValueError):
            update.normalize_row(row)

    def test_prize_merge_preserves_unpublished_old_value(self):
        old = {"rank1": {"perGame": 100, "winners": 2, "total": 200}}
        fresh = {"rank1": {"perGame": None, "winners": None, "total": None}}
        self.assertEqual(update.merge_prize_record(old, fresh), old)


class StoreParserTests(unittest.TestCase):
    def test_parse_synthetic_pyony_row(self):
        html = "<p>1 / 1 페이지</p><table><tr><td>1252</td><td>테스트판매점</td><td>자동</td><td>충북 괴산군 괴산읍</td></tr></table>"
        rows, details, total = stores.parse(html)
        self.assertEqual(rows, [(1252, "충북")])
        self.assertEqual(details[0]["name"], "테스트판매점")
        self.assertEqual(total, 1)

    def test_full_pagination_publishes_one_snapshot(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "stores.json"
            detail = Path(folder) / "stores_detail.json"
            snapshot = Path(folder) / "stores_snapshot.json"
            html_pages = {
                1: "<p>1 / 2 페이지</p><tr><td>1252</td><td>가게A</td><td>자동</td><td>충북 괴산군</td></tr>",
                2: "<p>2 / 2 페이지</p><tr><td>1251</td><td>가게B</td><td>수동</td><td>서울 강남구</td></tr>",
            }
            def fake_fetch(url):
                page_no = int(url.rsplit("=", 1)[1])
                return html_pages[page_no]
            with patch.object(stores, "OUT", str(out)), patch.object(stores, "DETAIL_OUT", str(detail)), patch.object(stores, "SNAPSHOT_OUT", str(snapshot)):
                stores.main(fetch=fake_fetch, delay=0)
            data = json.loads(snapshot.read_text(encoding="utf-8"))
            self.assertEqual(data["roundCount"], 2)
            self.assertEqual(data["detailRecordCount"], 2)
            self.assertEqual(len(data["details"]), 2)

    def test_incomplete_pagination_preserves_previous_snapshot(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "stores.json"
            detail = Path(folder) / "stores_detail.json"
            snapshot = Path(folder) / "stores_snapshot.json"
            snapshot.write_text('{"previous":true}', encoding="utf-8")
            def fake_fetch(url):
                page_no = int(url.rsplit("=", 1)[1])
                if page_no == 1:
                    return "<p>1 / 2 페이지</p><tr><td>1252</td><td>가게A</td><td>자동</td><td>충북 괴산군</td></tr>"
                return "<p>2 / 2 페이지</p>"
            with patch.object(stores, "OUT", str(out)), patch.object(stores, "DETAIL_OUT", str(detail)), patch.object(stores, "SNAPSHOT_OUT", str(snapshot)):
                with self.assertRaises(RuntimeError):
                    stores.main(fetch=fake_fetch, delay=0)
            self.assertEqual(snapshot.read_text(encoding="utf-8"), '{"previous":true}')


class PartnerApiValidationTests(unittest.TestCase):
    def test_unpublished_round_is_not_marked_complete(self):
        data = {"round": 1252, "status": {"stores": False}}
        self.assertIsNone(partner.round_records(data, 1252))

    def test_published_round_validates_fields(self):
        data = {
            "round": 1252,
            "status": {"stores": True},
            "stores": {
                "rank1": [{"name": "테스트점", "address": "충북 괴산군", "method": "자동", "winCount": 2,
                           "history": {"rank1": 4, "rank2": 3},
                           "nationalRank": {"rank": 10, "tied": True},
                           "url": "https://todaylotto.kr/store/abc123"}],
                "rank2": [],
            },
        }
        rows = partner.round_records(data, 1252)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["winCount"], 2)
        self.assertEqual(rows[0]["history"], {"rank1": 4, "rank2": 3})
        self.assertEqual(rows[0]["storeId"], "abc123")
        self.assertTrue(rows[0]["nationalRankTied"])

    def test_online_purchase_is_preserved_without_physical_address(self):
        data = {
            "round": 1252,
            "status": {"stores": True},
            "stores": {
                "rank1": [{"online": True, "winCount": 2, "method": None}],
                "rank2": [],
            },
        }
        rows = partner.round_records(data, 1252)
        self.assertEqual(rows[0]["name"], "인터넷 구매")
        self.assertEqual(rows[0]["address"], "")
        self.assertTrue(rows[0]["online"])
        self.assertEqual(rows[0]["sourceId"], "online-1-0")

    def test_reject_missing_win_count(self):
        data = {
            "round": 1252,
            "status": {"stores": True},
            "stores": {
                "rank1": [{"name": "카운트누락점", "address": "충북 괴산군", "method": "자동"}],
                "rank2": [],
            },
        }
        with self.assertRaisesRegex(ValueError, "winCount"):
            partner.round_records(data, 1252)

    def test_reject_round_mismatch(self):
        with self.assertRaises(ValueError):
            partner.round_records({"round": 1251, "status": {"stores": False}}, 1252)

    def test_reject_published_but_empty_stores(self):
        with self.assertRaises(ValueError):
            partner.round_records({"round": 1252, "status": {"stores": True}, "stores": {"rank1": [], "rank2": []}}, 1252)

    def test_atomic_json_writes_complete_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sample.json"
            partner.atomic_json(path, {"ok": True, "rows": [1, 2]})
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"ok": True, "rows": [1, 2]})

    def test_missing_api_key_is_not_a_successful_skip(self):
        with patch.object(partner, "KEY", ""):
            with self.assertRaises(partner.AuthenticationError):
                partner.main()


class VisionaryFallbackTests(unittest.TestCase):
    def test_visionary_record_converts_to_existing_prize_schema(self):
        record = {
            "round": 1252, "date": "2026-11-28", "numbers": [9, 19, 23, 28, 33, 44], "bonus": 43,
            "ranks": [{"rank": 1, "prize": 1759099758, "winners": 16}, {"rank": 2, "prize": 55844437, "winners": 84}],
            "firstPrizeMethods": {"auto": 10, "manual": 5, "semiAuto": 1}, "totalSales": 100000000000,
        }
        with patch.object(update, "VISIONARY_CACHE", None), patch.object(update.urllib.request, "urlopen", return_value=FakeResponse([record])):
            rows = update.visionary_records()
        row = rows[1252]
        self.assertEqual(update.normalize_row(row, 1252)[1], [9, 19, 23, 28, 33, 44, 43])
        prizes = update.prize_record(row)
        self.assertEqual(prizes["rank1"]["perGame"], 1759099758)
        self.assertEqual(prizes["rank1"]["winners"], 16)
        self.assertEqual(prizes["rank1"]["total"], 1759099758 * 16)
        self.assertEqual(prizes["semi"], 1)

    def test_fetch_rows_uses_visionary_when_official_bulk_fails(self):
        records = {1252: {"ltEpsd": 1252, "tm1WnNo": 9, "tm2WnNo": 19, "tm3WnNo": 23,
                          "tm4WnNo": 28, "tm5WnNo": 33, "tm6WnNo": 44, "bnsWnNo": 43,
                          "rnk1WnAmt": 100, "rnk1WnNope": 2}}
        with patch.object(update, "_fetch_rows_dhlottery", side_effect=RuntimeError("offline")), patch.object(update, "visionary_records", return_value=records):
            result = update.fetch_rows(1252, 1252)
        self.assertEqual(result[1252][0], [9, 19, 23, 28, 33, 44, 43])


class FakeResponse:
    def __init__(self, value): self.value = value
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self): return json.dumps(self.value).encode("utf-8")


if __name__ == "__main__":
    unittest.main()
