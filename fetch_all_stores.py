"""Download and validate the official government lottery retailer CSV.

The portal's file attachment identifiers are discovered from the public dataset page,
so no API key or third-party retailer API is used. Existing output is preserved on
any download, parsing, or completeness failure.
"""
from __future__ import annotations

import csv
import http.cookiejar
import io
import json
import os
import re
import tempfile
import time
import urllib.parse
import urllib.request
from http.client import IncompleteRead
from datetime import datetime, timezone
from pathlib import Path

PAGE_URL = "https://www.data.go.kr/data/15086355/fileData.do?recommendDataYn=Y"
DOWNLOAD_URL = "https://www.data.go.kr/cmm/cmm/fileDownload.do"
EXPECTED_TOTAL_ROWS = 23503
MIN_TOTAL_ROWS = 20000
OUT = Path("all_stores.json")
UA = "Mozilla/5.0 (compatible; KkiKkiPick/1.0; official public-data importer)"


def request(url: str, opener=None) -> bytes:
    headers = {
        "User-Agent": UA,
        "Accept": "text/csv,application/octet-stream,*/*",
        "Accept-Encoding": "identity",
        "Referer": PAGE_URL,
        "Connection": "close",
    }
    last = None
    for attempt in range(5):
        req = urllib.request.Request(url, headers=headers)
        try:
            client = opener or urllib.request.build_opener()
            with client.open(req, timeout=45) as response:
                payload = response.read()
                status = getattr(response, "status", 200)
                content_type = response.headers.get("Content-Type", "")
                final_url = response.geturl()
                if status != 200 or not payload:
                    raise RuntimeError(
                        f"공공데이터포털 비정상 응답: status={status}, "
                        f"content_type={content_type}, bytes={len(payload)}, url={final_url}"
                    )
                return payload
        except IncompleteRead as exc:
            last = RuntimeError(
                f"공공데이터포털 파일 전송 중단: partial={len(exc.partial or b'')} bytes, "
                f"expected_more={exc.expected}"
            )
        except Exception as exc:
            last = exc
        print(f"공식 파일 요청 재시도 {attempt + 1}/5: {type(last).__name__}: {last}", flush=True)
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"공공데이터포털 요청 실패: {last}")


def discover_metadata_url(page_html: bytes) -> str:
    text = page_html.decode("utf-8", "replace")
    if "15086355" not in text:
        raise RuntimeError("공공데이터포털 페이지에서 데이터셋 ID를 확인하지 못했습니다.")
    # The official page exposes its dataset UDDI in the column-definition link.
    match = re.search(r"/download/(uddi:[0-9a-fA-F-]{36})/columnDefExcel\.do", text)
    if not match:
        raise RuntimeError("공식 페이지에서 데이터셋 UDDI를 찾지 못했습니다.")
    params = urllib.parse.urlencode({
        "fileDetailSn": "1",
        "publicDataDetailPk": match.group(1),
        "publicDataPk": "15086355",
    })
    return "https://www.data.go.kr/tcs/dss/selectFileDataDownload.do?" + params


def build_download_url(metadata: dict) -> str:
    if not isinstance(metadata, dict) or metadata.get("status") is False:
        raise RuntimeError("공공데이터포털 파일 메타데이터 응답이 올바르지 않습니다.")
    file_id = str(metadata.get("atchFileId") or "").strip()
    if not re.fullmatch(r"FILE_[A-Za-z0-9_-]{6,}", file_id):
        raise RuntimeError("파일 메타데이터에 유효한 첨부파일 ID가 없습니다.")
    detail = str(metadata.get("fileDetailSn") or "1").strip()
    file_info = metadata.get("dataSetFileDetailInfo")
    file_info = file_info if isinstance(file_info, dict) else {}
    data_name = str(file_info.get("dataNm") or metadata.get("dataNm") or "").strip()
    if not data_name:
        raise RuntimeError("파일 메타데이터에 데이터셋 이름(dataNm)이 없습니다.")
    params = urllib.parse.urlencode({
        "atchFileId": file_id,
        "fileDetailSn": detail,
        "dataNm": data_name,
    })
    return "https://www.data.go.kr/cmm/cmm/fileDownload.do?" + params


def extract_expected_rows(page_html: bytes) -> int:
    from html.parser import HTMLParser

    class TextOnly(HTMLParser):
        def __init__(self):
            super().__init__()
            self.parts = []
        def handle_data(self, data):
            self.parts.append(data)

    parser = TextOnly()
    parser.feed(page_html.decode("utf-8", "replace"))
    plain = re.sub(r"\s+", " ", " ".join(parser.parts))
    match = re.search(r"전체\s*행\s*[:：]?\s*([0-9][0-9,]*)", plain)
    if not match:
        raise RuntimeError("공식 페이지에서 전체 행 수를 확인하지 못했습니다.")
    rows = int(match.group(1).replace(",", ""))
    if rows < MIN_TOTAL_ROWS:
        raise RuntimeError(f"공식 페이지의 전체 행 수가 비정상적으로 적습니다: {rows}")
    return rows


def extract_dataset_name(metadata: dict) -> str:
    file_info = metadata.get("dataSetFileDetailInfo")
    file_info = file_info if isinstance(file_info, dict) else {}
    name = str(file_info.get("dataNm") or metadata.get("dataNm") or "").strip()
    if not name:
        raise RuntimeError("파일 메타데이터에 데이터셋 이름(dataNm)이 없습니다.")
    return name


def extract_reference_date(data_name: str) -> str | None:
    match = re.search(r"(20[0-9]{6})$", data_name)
    if not match:
        return None
    raw = match.group(1)
    try:
        return datetime.strptime(raw, "%Y%m%d").date().isoformat()
    except ValueError:
        return None


def decode_csv(payload: bytes) -> str:
    for encoding in ("utf-8-sig", "cp949", "euc-kr"):
        try:
            return payload.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise RuntimeError("CSV 문자 인코딩을 판별하지 못했습니다.")


def parse_csv(payload: bytes, expected_rows: int = EXPECTED_TOTAL_ROWS) -> list[dict]:
    text = decode_csv(payload)
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise RuntimeError("CSV 헤더가 없습니다.")
    headers = {re.sub(r"\s+", "", h or ""): h for h in reader.fieldnames}
    def column(*names):
        for name in names:
            if name in headers:
                return headers[name]
        raise RuntimeError(f"필수 CSV 열 누락: {names}")

    name_col = column("판매점명", "상호", "판매점")
    address_col = column("도로명주소", "도로명 주소")
    type_col = column("판매점종류", "판매점 종류", "판매점유형")
    order_col = headers.get("순서") or headers.get("번호") or headers.get("순번")
    raw_rows = list(reader)
    if len(raw_rows) < MIN_TOTAL_ROWS:
        raise RuntimeError(f"CSV 행 수가 비정상적으로 적습니다: {len(raw_rows)}")
    if len(raw_rows) != expected_rows:
        raise RuntimeError(
            f"공식 메타데이터 기준 {expected_rows:,}행과 다릅니다: "
            f"{len(raw_rows):,}행. 파일을 교체하지 않습니다."
        )

    stores, seen = [], set()
    for row in raw_rows:
        kind = str(row.get(type_col, "")).strip()
        if kind not in ("1", "온라인복권", "온라인 복권"):
            continue
        name = str(row.get(name_col, "")).strip()
        address = str(row.get(address_col, "")).strip()
        if not name or not address:
            raise RuntimeError("온라인복권 판매점 중 상호 또는 도로명주소가 비어 있는 행이 있습니다.")
        key = (re.sub(r"\s+", "", name).casefold(), re.sub(r"\s+", "", address).casefold())
        if key in seen:
            continue
        seen.add(key)
        item = {"name": name, "roadAddress": address, "type": "online_lotto"}
        if order_col and row.get(order_col):
            item["sourceOrder"] = str(row[order_col]).strip()
        stores.append(item)
    if len(stores) < 5000:
        raise RuntimeError(f"로또 판매점 수가 비정상적으로 적습니다: {len(stores)}")
    return stores


def atomic_json(path: Path, value: object) -> None:
    fd, temp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent or Path(".")))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, separators=(",", ":"))
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
    except Exception:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise


def run(fetch=None) -> dict:
    # Keep one cookie jar across the dataset page, metadata and attachment download.
    # The portal may bind the attachment response to the anonymous page session.
    if fetch is None:
        cookie_jar = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cookie_jar))
        fetch = lambda url: request(url, opener=opener)
    page = fetch(PAGE_URL)
    metadata_url = discover_metadata_url(page)
    print(f"공식 파일 메타데이터 조회: {metadata_url}", flush=True)
    metadata_bytes = fetch(metadata_url)
    try:
        metadata = json.loads(metadata_bytes.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"공식 파일 메타데이터 JSON 해석 실패: {exc}")
    data_name = extract_dataset_name(metadata)
    expected_rows = extract_expected_rows(page)
    reference_date = extract_reference_date(data_name)
    download_url = build_download_url(metadata)
    print(f"공식 데이터셋 확인: {data_name} · 원본 행 {expected_rows:,}행 · 파일 URL 준비 완료", flush=True)
    csv_bytes = fetch(download_url)
    # HTML error/login pages must never be mistaken for CSV.
    if csv_bytes.lstrip().startswith((b"<!DOCTYPE", b"<html", b"<?xml")):
        raise RuntimeError("CSV 대신 HTML 응답을 받았습니다. 기존 파일을 유지합니다.")
    stores = parse_csv(csv_bytes, expected_rows=expected_rows)
    payload = {
        "schemaVersion": 1,
        "source": data_name,
        "sourceUrl": PAGE_URL,
        "referenceDate": reference_date,
        "fetchedAt": datetime.now(timezone.utc).isoformat(),
        "sourceRows": expected_rows,
        "onlineLottoStoreCount": len(stores),
        "stores": stores,
    }
    atomic_json(OUT, payload)
    print(f"공식 판매점 마스터 저장: 전체 {expected_rows:,}행 검증 / 로또 판매점 {len(stores):,}곳", flush=True)
    return payload


if __name__ == "__main__":
    run()
