import unittest
from fetch_all_stores import parse_csv, discover_download_url


class GovernmentStoreCsvTests(unittest.TestCase):
    def test_uses_official_dataset_history_route_when_attachment_id_is_hidden(self):
        html = b"""<html><script>window.open('/download/uddi:ef7ca84b-c2bc-404a-9743-85752073b61b/columnDefExcel.do?fileName=test&publicDataHistSn=3', '_blank')</script></html>"""
        url = discover_download_url(html)
        self.assertIn("/download/uddi:ef7ca84b-c2bc-404a-9743-85752073b61b/fileDownload.do?", url)
        self.assertIn("publicDataHistSn=3", url)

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
