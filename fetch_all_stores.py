"""Download and validate the official government lottery retailer CSV.

The portal's file attachment identifiers are discovered from the public dataset page,
so no API key or third-party retailer API is used. Existing output is preserved on
any download, parsing, or completeness failure.
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import tempfile
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

PAGE_URL = "https://www.data.go.kr/data/15086355/fileData.do?recommendDataYn=Y"
DOWNLOAD_URL = "https://www.data.go.kr/cmm/cmm/fileDownload.do"
EXPECTED_TOTAL_ROWS = 23503
MIN_TOTAL_ROWS = 20000
OUT = Path("all_stores.json")
UA = "Mozilla/5.0 (compatible; KkiKkiPick/1.0; official public-data importer)"


class AttachmentParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.details = set()
        self.links = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        for key, value in attrs.items():
            if not value:
                continue
            decoded = urllib.parse.unquote(value)
            self.ids.update(re.findall(r"FILE_[A-Za-z0-9_-]{8,}", decoded))
            self.details.update(re.findall(r"fileDetailSn[=:]['\" ]*(\d+)", decoded))
            if tag == "a" and key == "href":
                self.links.append(value)


def request(url: str) -> bytes:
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
            with urllib.request.urlopen(req, timeout=30) as response:
                payload = response.read()
                if not payload:
                    raise RuntimeError("공공데이터포털 응답 파일이 비어 있습니다.")
                return payload
        except Exception as exc:
            last = exc
            print(f"공식 파일 요청 재시도 {attempt + 1}/5: {type(exc).__name__}: {exc}")
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"공공데이터포털 요청 실패: {last}")


def discover_download_url(page_html: bytes) -> str:
    text = page_html.decode("utf-8", "replace")
    if "15086355" not in text:
        raise RuntimeError("공공데이터포털 페이지에서 데이터셋 ID를 확인하지 못했습니다.")
    parser = AttachmentParser()
    parser.feed(text)
    # Some portal versions put attachment metadata in inline JavaScript rather than
    # ordinary HTML attributes. Inspect the full document as well.
    parser.ids.update(re.findall(r"FILE_[A-Za-z0-9_-]{8,}", text))
    parser.details.update(re.findall(r"fileDetailSn[=:][^0-9]{0,10}([0-9]+)", text))
    # Ignore HTML form placeholders such as "limitAtchFileId"; they are not
    # actual attachment identifiers and produce misleading download URLs.
    for match in re.finditer(r"(?:atchFileId|fileId|file_id)[^A-Za-z0-9_-]{0,12}([A-Za-z0-9_-]{8,})", text, re.I):
        candidate = match.group(1)
        if candidate.lower() not in {"limitatchfileid", "atchfileid", "fileid", "file_id"} and "limit" not in candidate.lower():
            parser.ids.add(candidate)
    for term in ("atchFileId", "fileDetailSn", "fileDownload", "downloadFile", "FILE_"):
        positions = [m.start() for m in re.finditer(re.escape(term), text, re.I)]
        for pos in positions[:8]:
            print(f"공식 페이지 첨부파일 메타데이터 [{term}]: {text[max(0,pos-140):pos+260]}")
    # Newer portal pages expose dataset UDDI/history in the column-definition
    # route while hiding the CSV attachment ID behind a CAPTCHA form. Probe the
    # sibling file-download route derived from that exact official page URL.
    route_pos = text.find("columnDefExcel.do")
    if route_pos >= 0:
        start = text.rfind("/download/uddi:", 0, route_pos)
        end = text.find("'", route_pos)
        if end < 0:
            end = text.find('"', route_pos)
        if start >= 0 and end > route_pos:
            relative = text[start:end].replace("columnDefExcel.do", "fileDownload.do")
            candidate = urllib.parse.urljoin(PAGE_URL, relative)
            parts = urllib.parse.urlsplit(candidate)
            if parts.scheme == "https" and parts.netloc == "www.data.go.kr":
                print(f"공식 페이지에서 확인한 데이터셋 다운로드 경로 후보: {candidate}")
                return candidate
    # Prefer an explicit attachment download link embedded by the portal.
    for link in parser.links:
        decoded = urllib.parse.unquote(link)
        if "fileDownload.do" in decoded and "atchFileId=" in decoded:
            absolute = urllib.parse.urljoin(PAGE_URL, decoded)
            parts = urllib.parse.urlsplit(absolute)
            if parts.scheme == "https" and parts.netloc == "www.data.go.kr":
                return absolute
    if parser.ids:
        file_id = sorted(parser.ids)[0]
        detail = sorted(parser.details)[0] if parser.details else "1"
        query = urllib.parse.urlencode({"atchFileId": file_id, "fileDetailSn": detail})
        return DOWNLOAD_URL + "?" + query
    hints = []
    for term in ("atchFileId", "fileDetailSn", "fileDownload", "download", "FILE_"):
        pos = text.lower().find(term.lower())
        if pos >= 0:
            hints.append(f"{term}: {text[max(0, pos-100):pos+260]}")
    raise RuntimeError(
        "공식 페이지에서 CSV 첨부파일 식별자를 찾지 못했습니다. "
        "다운로드 주소를 추측하지 않고 기존 데이터를 보존합니다. "
        + " | ".join(hints)
    )


def decode_csv(payload: bytes) -> str:
    for encoding in ("utf-8-sig", "cp949", "euc-kr"):
        try:
            return payload.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise RuntimeError("CSV 문자 인코딩을 판별하지 못했습니다.")


def parse_csv(payload: bytes) -> list[dict]:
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
    if len(raw_rows) != EXPECTED_TOTAL_ROWS:
        raise RuntimeError(
            f"공식 메타데이터 기준 {EXPECTED_TOTAL_ROWS:,}행과 다릅니다: "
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


def run(fetch=request) -> dict:
    page = fetch(PAGE_URL)
    download_url = discover_download_url(page)
    print(f'공식 판매점 CSV 다운로드 주소: {download_url}')
    csv_bytes = fetch(download_url)
    # HTML error/login pages must never be mistaken for CSV.
    if csv_bytes.lstrip().startswith((b"<!DOCTYPE", b"<html", b"<?xml")):
        raise RuntimeError("CSV 대신 HTML 응답을 받았습니다. 기존 파일을 유지합니다.")
    stores = parse_csv(csv_bytes)
    payload = {
        "schemaVersion": 1,
        "source": "기획예산처_복권판매점 목록_20260820",
        "sourceUrl": PAGE_URL,
        "referenceDate": "2026-08-20",
        "fetchedAt": datetime.now(timezone.utc).isoformat(),
        "sourceRows": EXPECTED_TOTAL_ROWS,
        "onlineLottoStoreCount": len(stores),
        "stores": stores,
    }
    atomic_json(OUT, payload)
    print(f"공식 판매점 마스터 저장: 전체 {EXPECTED_TOTAL_ROWS:,}행 검증 / 로또 판매점 {len(stores):,}곳")
    return payload


if __name__ == "__main__":
    run()
