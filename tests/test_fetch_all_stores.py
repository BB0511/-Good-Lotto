import unittest
from fetch_all_stores import parse_csv, discover_metadata_url, build_download_url, extract_expected_rows, extract_reference_date


class GovernmentStoreCsvTests(unittest.TestCase):
    def test_builds_official_metadata_lookup_from_dataset_uddi(self):
        html = b"""<html><body>15086355</body><script>window.open('/download/uddi:ef7ca84b-c2bc-404a-9743-85752073b61b/columnDefExcel.do?fileName=test&publicDataHistSn=3', '_blank')</script></html>"""
        url = discover_metadata_url(html)
        self.assertIn("/tcs/dss/selectFileDataDownload.do?", url)
        self.assertIn("publicDataPk=15086355", url)
        self.assertIn("publicDataDetailPk=uddi%3Aef7ca84b-c2bc-404a-9743-85752073b61b", url)

    def test_extracts_row_count_from_official_page_text(self):
        html = "<html><body><div>전체 행</div><strong>23,503</strong></body></html>".encode()
        self.assertEqual(extract_expected_rows(html), 23503)

    def test_extracts_reference_date_from_dataset_name(self):
        self.assertEqual(extract_reference_date("기획예산처_복권판매점 목록_20260820"), "2026-08-20")
        self.assertIsNone(extract_reference_date("기획예산처_복권판매점 목록"))

    def test_builds_real_file_download_url_from_metadata(self):
        url = build_download_url({
            "status": True,
            "atchFileId": "FILE_000000003187374",
            "fileDetailSn": "1",
            "dataSetFileDetailInfo": {"dataNm": "기획예산처_복권판매점 목록_20260820"},
        })
        self.assertIn("/cmm/cmm/fileDownload.do?", url)
        self.assertIn("atchFileId=FILE_000000003187374", url)
        self.assertIn("fileDetailSn=1", url)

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
