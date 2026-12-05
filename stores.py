"""1등 판매점 지역 집계와 개별 판매점(상호·방식·주소) 자료 수집."""
import json, os, re, sys, time, tempfile, urllib.request
from html.parser import HTMLParser
from pathlib import Path

BASE = "https://pyony.com/lotto/win-stores/?page=%d"
OUT = "stores.json"
DETAIL_OUT = "stores_detail.json"
SNAPSHOT_OUT = "stores_snapshot.json"
PREF = [("충청북", "충북"), ("충청남", "충남"), ("전라북", "전북"), ("전북", "전북"), ("전라남", "전남"),
        ("경상북", "경북"), ("경상남", "경남"), ("서울", "서울"), ("부산", "부산"), ("대구", "대구"),
        ("인천", "인천"), ("광주", "광주"), ("대전", "대전"), ("울산", "울산"), ("세종", "세종"),
        ("경기", "경기"), ("강원", "강원"), ("충북", "충북"), ("충남", "충남"), ("전남", "전남"),
        ("경북", "경북"), ("경남", "경남"), ("제주", "제주")]


def sido(addr):
    parts = addr.strip().split()
    if not parts:
        return None
    for k, v in PREF:
        if parts[0].startswith(k):
            return v
    return None


class Rows(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.cur, self.cell, self.text = [], None, None, []

    def handle_starttag(self, t, a):
        if t == "tr":
            self.cur = []
        elif t in ("td", "th") and self.cur is not None:
            self.cell = []

    def handle_endtag(self, t):
        if t in ("td", "th") and self.cur is not None and self.cell is not None:
            self.cur.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif t == "tr" and self.cur is not None:
            self.rows.append(self.cur)
            self.cur = None

    def handle_data(self, d):
        self.text.append(d)
        if self.cell is not None:
            self.cell.append(d)


def parse(html):
    p = Rows()
    p.feed(html)
    out, details = [], []
    for c in p.rows:
        if len(c) >= 4 and re.fullmatch(r"\d{1,4}", c[0]):
            round_no, name, mode, address = int(c[0]), c[1].strip(), c[2].strip(), c[-1].strip()
            region = sido(address)
            out.append((round_no, region))
            if name and address:
                details.append({"round": round_no, "rank": 1, "name": name, "mode": mode, "address": address, "sido": region, "winCount": 1, "online": False, "source": "pyony.com"})
    m = re.search(r"(\d+)\s*/\s*(\d+)\s*페이지", " ".join(p.text))
    return out, details, (int(m.group(2)) if m else None)


def get(url):
    last = None
    for i in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; KkiKkiLottoUpdater/1.1)"})
            with urllib.request.urlopen(req, timeout=30) as response:
                return response.read().decode("utf-8", "ignore")
        except Exception as e:
            last = e
            time.sleep(5 * (i + 1))
    raise last


def atomic_json(path, value):
    directory = os.path.dirname(os.path.abspath(path))
    fd, temp_name = tempfile.mkstemp(prefix=os.path.basename(path) + ".", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(value, f, ensure_ascii=False, separators=(",", ":"))
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def load_json(path, default):
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return default


def main(fetch=get, delay=0.7):
    # 페이지 순서가 바뀌거나 회차 경계가 잘리는 일을 막기 위해 매주 전체 목록을 다시 수집합니다.
    # 중간 실패 시 파일을 쓰지 않으므로 이전 정상 데이터는 그대로 보존됩니다.
    full = True
    agg, order, detail_rows, total, page, total_records = {}, [], [], None, 1, 0
    reached_last = False
    limit = 10 ** 6
    while page <= limit:
        rows, details, tp = parse(fetch(BASE % page))
        if tp:
            if total is not None and tp != total:
                raise RuntimeError(f"전체 페이지 수가 수집 중 변경되었습니다({total} → {tp}). 기존 파일을 유지합니다.")
            total = tp
        if not rows:
            print("빈 페이지:", page)
            break
        for r, region in rows:
            total_records += 1
            if r not in agg:
                agg[r] = {}
                order.append(r)
            if region:
                agg[r][region] = agg[r].get(region, 0) + 1
        detail_rows.extend(details)
        if page % 25 == 0:
            print("페이지", page, "/", total, "판매점", len(detail_rows))
        if total and page >= total:
            reached_last = True
            break
        page += 1
        time.sleep(delay)

    if not agg:
        raise RuntimeError("판매점 데이터를 가져오지 못했습니다. 기존 파일을 유지합니다.")
    if not total:
        raise RuntimeError("전체 페이지 수를 확인하지 못했습니다. 완전성을 검증할 수 없어 기존 파일을 유지합니다.")
    if full and not reached_last:
        raise RuntimeError(f"전체 페이지 수집 미완료({page-1}/{total}). 기존 파일을 유지합니다.")
    if len(detail_rows) != total_records:
        # Every valid winning row must retain its shop/address detail. Do not silently publish a partial list.
        raise RuntimeError(f"상세 판매점 행 수가 수집 행 수와 다릅니다({len(detail_rows)} / {total_records}). 기존 파일을 유지합니다.")

    merged = {str(k): agg[k] for k in sorted(agg)}
    details = detail_rows
    snapshot = {
        "schemaVersion": 1,
        "source": "pyony.com",
        "fetchedAt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "pagesFetched": page,
        "aggregate": merged,
        "details": details,
        "roundCount": len(merged),
        "detailRecordCount": len(details),
    }
    # The app consumes this single atomic snapshot to avoid aggregate/detail version mismatch.
    atomic_json(SNAPSHOT_OUT, snapshot)
    # Keep the original files for compatibility with older deployed versions.
    atomic_json(OUT, merged)
    atomic_json(DETAIL_OUT, details)
    print("판매점 지역 집계:", len(merged), "회차 / 개별 판매점 당첨행:", len(details), "건 / 페이지:", page, "/ 모드:", "전체" if full else "최근 12페이지")


if __name__ == "__main__":
    main()
