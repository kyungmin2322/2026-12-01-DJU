"""한국어 위키백과 '2026년 한국시리즈' 문서에서 1~5차전 결과를 모으는 프로그램.

사용법:
    python collector.py            # 캐시가 있으면 새 요청 없이 캐시 사용
    python collector.py --refresh  # 문서를 다시 가져옴
"""

import json
import re
import sys
import time
import urllib.error
import urllib.request
import urllib.robotparser
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path

SOURCE_URL = "https://ko.wikipedia.org/wiki/2026%EB%85%84_%ED%95%9C%EA%B5%AD%EC%8B%9C%EB%A6%AC%EC%A6%88"
ROBOTS_URL = "https://ko.wikipedia.org/robots.txt"
USER_AGENT = "cnc-collector/1.0 (https://github.com/kyungmin2322/2026-12-01-DJU)"

BASE_DIR = Path(__file__).resolve().parent
CACHE_HTML = BASE_DIR / ".cache" / "kbo.html"
CACHE_META = BASE_DIR / ".cache" / "kbo.json"
OUTPUT_FILE = BASE_DIR / "collected.json"


class CollectError(Exception):
    """수집을 계속할 수 없을 때 발생시키는 오류."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """정해진 주소 외의 요청이 생기지 않도록 주소 이동을 따라가지 않는다."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def retry_after_seconds(value):
    """Retry-After 헤더(초 또는 날짜)를 대기 시간(초)으로 바꾼다. 없으면 60초."""
    if not value:
        return 60
    if value.strip().isdigit():
        return int(value)
    try:
        return max(0, (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds())
    except (TypeError, ValueError):
        return 60


def request_once(url):
    """요청을 한 번 보낸다. 429는 기다린 뒤 한 번만 재시도하고, 403은 바로 멈춘다."""
    for attempt in (1, 2):
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with OPENER.open(request, timeout=30) as response:
                return response.read().decode("utf-8")
        except urllib.error.HTTPError as error:
            if error.code == 403:
                raise CollectError(f"403 접근 거부: {url} (재시도하지 않고 멈춥니다)") from error
            if error.code == 429 and attempt == 1:
                wait = retry_after_seconds(error.headers.get("Retry-After"))
                print(f"429 요청 제한: {wait:.0f}초 기다린 뒤 한 번만 다시 시도합니다.")
                time.sleep(wait)
                continue
            raise CollectError(f"HTTP {error.code} 오류: {url}") from error
        except urllib.error.URLError as error:
            raise CollectError(f"연결 실패: {url} ({error.reason})") from error
        except TimeoutError as error:
            # 응답을 기다리거나 읽는 중에 시간이 초과된 경우. 요청을 반복하지 않고 멈춘다.
            raise CollectError(f"응답 시간 초과(30초): {url} (잠시 뒤 다시 실행하세요)") from error


def load_page(refresh):
    """캐시가 있으면 사용하고, 없으면 robots.txt 확인 후 문서를 한 번 가져온다.

    반환값: (문서 HTML, 실제로 가져온 시각)
    """
    if CACHE_HTML.exists() and CACHE_META.exists() and not refresh:
        print("캐시 사용(새 요청 없음): .cache/kbo.html")
        meta = json.loads(CACHE_META.read_text(encoding="utf-8"))
        return CACHE_HTML.read_text(encoding="utf-8"), meta["fetched_at"]

    parser = urllib.robotparser.RobotFileParser()
    parser.parse(request_once(ROBOTS_URL).splitlines())
    if not parser.can_fetch(USER_AGENT, SOURCE_URL):
        raise CollectError(f"robots.txt가 수집을 허용하지 않습니다: {SOURCE_URL}")
    print(f"robots.txt 허용 확인: {SOURCE_URL}")

    time.sleep(1)  # 요청 사이에 간격을 둔다.
    page = request_once(SOURCE_URL)
    fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    CACHE_HTML.parent.mkdir(exist_ok=True)
    CACHE_HTML.write_text(page, encoding="utf-8")
    CACHE_META.write_text(json.dumps({"fetched_at": fetched_at}), encoding="utf-8")
    return page, fetched_at


class RecordTableParser(HTMLParser):
    """'경기 기록' 절의 첫 번째 표를 [(글자, 가로 칸수, 세로 칸수), ...] 행 목록으로 읽는다.

    링크나 굵은 글씨는 표시 글자만 남고, 각주(sup)와 style 내용은 버린다.
    """

    def __init__(self):
        super().__init__()
        self.in_section = False
        self.in_table = False
        self.done = False
        self.skip = 0
        self.rows = []
        self.cell = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if self.done:
            return
        if tag == "h2":
            # 다음 h2가 나오면 '경기 기록' 절이 끝난 것이다.
            self.in_section = attrs.get("id") == "경기_기록"
        elif self.in_section and tag == "table":
            if self.in_table:
                raise CollectError("경기 기록 표 안에 또 다른 표가 있어 읽을 수 없습니다.")
            self.in_table = True
        elif self.in_table:
            if tag in ("sup", "style"):
                self.skip += 1
            elif tag == "tr":
                self.rows.append([])
            elif tag in ("td", "th") and self.rows:
                self.cell = [[], int(attrs.get("colspan") or 1), int(attrs.get("rowspan") or 1)]
            elif tag == "br" and self.cell:
                self.cell[0].append(" ")

    def handle_endtag(self, tag):
        if not self.in_table:
            return
        if tag in ("sup", "style"):
            self.skip = max(0, self.skip - 1)
        elif tag in ("td", "th") and self.cell:
            text = " ".join("".join(self.cell[0]).split())
            self.rows[-1].append((text, self.cell[1], self.cell[2]))
            self.cell = None
        elif tag == "table":
            self.in_table = False
            self.done = True

    def handle_data(self, data):
        if self.in_table and self.cell and not self.skip:
            self.cell[0].append(data)


def expand_spans(rows):
    """합쳐진 칸(rowspan, colspan)을 풀어 모든 행이 같은 열 위치를 갖게 한다."""
    grid, pending = [], {}  # pending: 열 번호 -> (글자, 남은 행 수)
    for row in rows:
        line, cells, column = [], list(row), 0
        while cells or column in pending:
            if column in pending:
                text, left = pending.pop(column)
                line.append(text)
                if left > 1:
                    pending[column] = (text, left - 1)
                column += 1
                continue
            text, colspan, rowspan = cells.pop(0)
            for _ in range(colspan):
                line.append(text)
                if rowspan > 1:
                    pending[column] = (text, rowspan - 1)
                column += 1
        grid.append(line)
    return grid


def build_items(page):
    """요약 표에서 1~5차전을 읽어 날짜 최신순 결과 목록을 만든다."""
    parser = RecordTableParser()
    parser.feed(page)
    if not parser.done:
        raise CollectError("'경기 기록' 절에서 요약 표를 찾지 못했습니다.")
    grid = expand_spans(parser.rows)

    header = [name.replace(" ", "") for name in grid[0]]
    wanted = {"date": "일시", "game": "경기", "away": "원정팀", "score": "스코어", "home": "홈팀", "stadium": "개최구장"}
    columns = {}
    for key, label in wanted.items():
        # '원정팀(선공)'처럼 괄호 설명이 붙은 제목도 인정한다.
        found = [i for i, name in enumerate(header) if name.split("(")[0] == label]
        if len(found) != 1:
            raise CollectError(f"표 제목에서 '{label}' 열을 찾지 못했습니다. 읽은 제목: {header}")
        columns[key] = found[0]

    games = {}
    for line in grid[1:]:
        if len(line) != len(header):
            continue
        row = {key: line[index] for key, index in columns.items()}
        number = re.fullmatch(r"([1-5])차전", row["game"])
        if not number:
            continue
        number = int(number.group(1))
        date = re.match(r"(\d{1,2})월\s*(\d{1,2})일", row["date"])
        score = re.fullmatch(r"(\d+)\s*[-–:]\s*(\d+)", row["score"])
        if not (date and score and row["away"] and row["home"] and row["stadium"]):
            raise CollectError(f"{number}차전의 필수 항목을 읽을 수 없습니다: {row}")
        if number in games:
            raise CollectError(f"{number}차전 행이 두 번 나옵니다.")
        try:
            day = datetime(2026, int(date.group(1)), int(date.group(2))).strftime("%Y-%m-%d")
        except ValueError as error:
            raise CollectError(f"{number}차전 날짜가 잘못되었습니다: {row['date']}") from error

        away_score, home_score = int(score.group(1)), int(score.group(2))
        if away_score > home_score:
            result = f"승리 {row['away']}"
        elif home_score > away_score:
            result = f"승리 {row['home']}"
        else:
            result = "무승부"
        games[number] = {
            "title": f"{row['away']} {away_score} : {home_score} {row['home']}",
            "detail": (
                f"{day} · 2026 KBO 한국시리즈 {number}차전 · {result} · "
                f"원정 {row['away']}, 홈 {row['home']} · 구장 {row['stadium']}"
            ),
            "url": f"{SOURCE_URL}#{number}차전",
            "date_kst": day,
        }

    if sorted(games) != [1, 2, 3, 4, 5]:
        raise CollectError(f"1~5차전이 모두 필요하지만 읽은 경기는 {sorted(games)}입니다.")
    return sorted(games.values(), key=lambda item: item["date_kst"], reverse=True)


def main():
    # Windows 터미널에서 한글이 깨지지 않도록 UTF-8로 출력한다.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    try:
        page, fetched_at = load_page(refresh="--refresh" in sys.argv[1:])
        result = {
            "source_id": "kbo",
            "title": "KBO 최근 경기 결과",
            "source_name": "한국어 위키백과",
            "source_url": SOURCE_URL,
            "license": "CC BY-SA 4.0",
            "collected_at": fetched_at,  # 실제로 문서를 가져온 시각
            "items": build_items(page),
        }
    except CollectError as error:
        print(f"수집 실패: {error}", file=sys.stderr)
        return 1

    text = json.dumps(result, ensure_ascii=False, indent=2)
    OUTPUT_FILE.write_text(text + "\n", encoding="utf-8")
    print(text)
    print(f"\n저장 완료: {OUTPUT_FILE.name} ({len(result['items'])}건)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
