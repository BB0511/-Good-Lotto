import unittest
from fetch_all_stores import parse_csv


class GovernmentStoreCsvTests(unittest.TestCase):
    def test_filters_lotto_and_deduplicates_exact_name_address(self):
        rows = ["순서,판매점명,도로명주소,판매점종류"]
        for i in range(1, 23504):
            rows.append(f'{i},점포{i},서울 중구 테스트로 {i},1')
        rows[1] = "1,꽃길복권방,서울 강북구 덕릉로 140,1"
        rows[2] = "2,꽃길복권방,서울 강북구 덕릉로 140,1"
        rows[3] = "3,인쇄복권점,서울 중구 테스트로 3,2"
        stores = parse_csv(("\n".join(rows)).encode("utf-8"))
        self.assertEqual(len(stores), 23501)
        self.assertEqual(stores[0]["name"], "꽃길복권방")
        self.assertNotIn("인쇄복권점", {x["name"] for x in stores})

    def test_rejects_incomplete_dataset(self):
        with self.assertRaises(RuntimeError):
            parse_csv("판매점명,도로명주소,판매점종류\n점포,주소,1".encode("utf-8"))


if __name__ == "__main__":
    unittest.main()
