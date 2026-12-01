"""collected.json의 내용을 Discord Webhook으로 보내는 프로그램.

사용법:
    python discord_bot.py          # 미리보기 (보내지 않음)
    python discord_bot.py --send   # 실제로 한 번 전송

Webhook 주소는 .env의 DISCORD_WEBHOOK_URL에서 읽고, .env 파일이 없으면
같은 이름의 환경 변수에서 읽습니다. 주소는 어디에도 출력하지 않습니다.
"""

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote, urlsplit

BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = BASE_DIR / "collected.json"
ENV_FILE = BASE_DIR / ".env"
ENV_NAME = "DISCORD_WEBHOOK_URL"
USER_AGENT = "cnc-discord-notifier/1.0"
ITEM_COUNT = 5

LICENSE_URLS = {
    "CC BY-SA 4.0": "https://creativecommons.org/licenses/by-sa/4.0/",
    "CC BY-SA 3.0": "https://creativecommons.org/licenses/by-sa/3.0/",
}


class BotError(Exception):
    """사용자에게 그대로 보여 줘도 되는(비밀 값이 없는) 오류. stage는 오류가 난 단계."""

    def __init__(self, stage, message):
        super().__init__(f"[{stage}] {message}")


# ---------------------------------------------------------------- 데이터 읽기

def require_text(value, name):
    """비어 있지 않은 문자열인지 확인한다."""
    if not isinstance(value, str) or not value.strip():
        raise BotError("데이터 읽기", f"collected.json의 {name} 값이 비어 있거나 글자가 아닙니다.")
    return value.strip()


def require_link(value, name):
    """http(s) 링크인지 확인한다."""
    link = require_text(value, name)
    if urlsplit(link).scheme not in ("http", "https") or any(ch.isspace() for ch in link):
        raise BotError("데이터 읽기", f"collected.json의 {name} 값이 올바른 링크가 아닙니다.")
    return link


def load_data(path=DATA_FILE):
    """collected.json을 읽고 필수 항목, 5건, 중복 여부를 확인한다."""
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError as error:
        raise BotError("데이터 읽기", "collected.json이 없습니다. 1단계 수집기를 먼저 실행하세요.") from error
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise BotError("데이터 읽기", f"collected.json을 읽을 수 없습니다: {error}") from error

    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise BotError("데이터 읽기", "collected.json에 items 목록이 없습니다.")
    for key in ("title", "source_name"):
        require_text(data.get(key), key)
    require_link(data.get("source_url"), "source_url")
    if "license" not in data:
        raise BotError("데이터 읽기", "collected.json에 license 항목이 없습니다.")
    if data["license"] is not None and data["license"] not in LICENSE_URLS:
        raise BotError("데이터 읽기", "라이선스 링크를 알 수 없는 license 값입니다. 추측하지 않고 멈춥니다.")
    if len(data["items"]) != ITEM_COUNT:
        raise BotError("데이터 읽기", f"항목이 {ITEM_COUNT}건이어야 하는데 {len(data['items'])}건입니다.")

    for number, item in enumerate(data["items"], 1):
        if not isinstance(item, dict):
            raise BotError("데이터 읽기", f"{number}번째 항목의 형식이 잘못되었습니다.")
        require_text(item.get("title"), f"{number}번째 title")
        require_text(item.get("detail"), f"{number}번째 detail")
        require_link(item.get("url"), f"{number}번째 url")
    if len({item["url"] for item in data["items"]}) != ITEM_COUNT:
        raise BotError("데이터 읽기", "같은 링크를 가진 항목이 중복되어 있습니다.")
    return data


# ---------------------------------------------------------------- 메시지 구성

def escape_markdown(text):
    """글 제목의 기호가 Discord 서식으로 해석되지 않도록 처리한다."""
    return re.sub(r"([\\*_~`|\[\]])", r"\\\1", text)


def safe_link(url):
    """한글과 괄호를 인코딩해 Discord에서 링크가 중간에 끊기지 않게 한다."""
    return quote(url, safe=":/?#@!$&'*+,;=%-._~")


def footer_text(data):
    """메시지 아래에 넣을 출처·라이선스 문구를 만든다."""
    lines = [f"출처: {data['source_name']}", safe_link(data["source_url"])]
    if data["license"]:
        lines.append(f"데이터 가공 · 라이선스: {data['license']}")
        lines.append(LICENSE_URLS[data["license"]])
    return "\n".join(lines)


def build_payload(data):
    """Embed 1개에 항목별 필드를 담은 Webhook 요청 본문을 만든다."""
    fields = [
        {
            "name": escape_markdown(item["title"].strip()),
            "value": f"{escape_markdown(item['detail'].strip())}\n[원문 보기]({safe_link(item['url'].strip())})",
            "inline": False,
        }
        for item in data["items"]
    ]
    embed = {
        "title": data["title"].strip(),
        "url": safe_link(data["source_url"]),  # 제목을 누르면 출처로 이동
        "fields": fields,
        "footer": {"text": footer_text(data)},
    }
    # 데이터에 @everyone 같은 글자가 있어도 알림이 가지 않게 한다.
    return {"embeds": [embed], "allowed_mentions": {"parse": []}}


def check_payload(payload, data):
    """전송 전에 Embed·필드 수, 링크, 출처·라이선스 표시, Discord 길이 제한을 확인한다."""
    def fail(message):
        raise BotError("전송 전 검증", message)

    embeds = payload.get("embeds", [])
    if len(embeds) != 1:
        fail(f"Embed는 1개여야 하는데 {len(embeds)}개입니다.")
    embed = embeds[0]
    fields = embed.get("fields", [])
    if not (len(fields) == len(data["items"]) == ITEM_COUNT):
        fail(f"항목 {len(data['items'])}건과 필드 {len(fields)}개가 맞지 않습니다.")

    for number, (field, item) in enumerate(zip(fields, data["items"]), 1):
        if field.get("inline") is not False:
            fail(f"{number}번째 필드가 inline: false가 아닙니다.")
        if field["name"] != escape_markdown(item["title"].strip()):
            fail(f"{number}번째 필드 이름이 항목 제목과 다릅니다.")
        if escape_markdown(item["detail"].strip()) not in field["value"]:
            fail(f"{number}번째 필드에 설명이 빠졌습니다.")
        if f"]({safe_link(item['url'].strip())})" not in field["value"]:
            fail(f"{number}번째 필드에 원문 링크가 빠졌습니다.")

    footer = embed.get("footer", {}).get("text", "")
    required = [data["source_name"], safe_link(data["source_url"])]
    if data["license"]:
        required += ["데이터 가공", data["license"], LICENSE_URLS[data["license"]]]
    missing = [text for text in required if text not in footer]
    if missing:
        fail(f"출처·라이선스 표시가 빠졌습니다: {missing}")

    # Discord 길이 제한: 넘으면 자르지 않고 멈춘다.
    limits = [("제목", embed["title"], 256), ("아래 문구", footer, 2048)]
    for number, field in enumerate(fields, 1):
        limits += [(f"{number}번째 필드 이름", field["name"], 256), (f"{number}번째 필드 내용", field["value"], 1024)]
    for name, text, limit in limits:
        if len(text) > limit:
            fail(f"{name}이(가) {limit}자를 넘습니다({len(text)}자).")
    total = sum(len(text) for _, text, _ in limits)
    if total > 6000:
        fail(f"Embed 전체 글자 수가 6000자를 넘습니다({total}자).")


def print_preview(payload):
    """보낼 메시지의 모습을 터미널에 보여 준다."""
    embed = payload["embeds"][0]
    print("===== 메시지 미리보기 =====")
    print(f"제목: {embed['title']}")
    for number, field in enumerate(embed["fields"], 1):
        print(f"\n[{number}] {field['name']}")
        print("    " + field["value"].replace("\n", "\n    "))
    print("\n----- 아래 문구 -----")
    print(embed["footer"]["text"])
    print("===========================")
    print(f"검증 통과: Embed {len(payload['embeds'])}개, 필드 {len(embed['fields'])}개(모두 inline: false), 출처·라이선스 표시 확인")


# ---------------------------------------------------------------- Webhook 주소

def read_webhook_url():
    """.env에서 주소를 읽고, .env 파일이 없으면 환경 변수에서 읽는다. 값은 출력하지 않는다."""
    if not ENV_FILE.exists():
        return os.environ.get(ENV_NAME, "").strip()
    try:
        lines = ENV_FILE.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError):
        # 원래 오류 내용에는 파일의 일부가 담길 수 있으므로 연결하지 않는다.
        raise BotError("설정 읽기", ".env를 읽을 수 없습니다. UTF-8 형식으로 저장했는지 확인하세요.") from None
    value = ""
    for line in lines:
        match = re.match(rf"\s*(?:export\s+)?{ENV_NAME}\s*=(.*)$", line)
        if match:
            value = match.group(1).strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1].strip()
    return value


def is_webhook_url(url):
    """Discord Webhook 주소 형식인지 확인한다. 다른 서버로는 보내지 않는다."""
    return bool(
        re.fullmatch(
            r"https://(?:(?:ptb|canary)\.)?discord(?:app)?\.com/api/(?:v\d+/)?webhooks/\d+/[A-Za-z0-9_-]+/?",
            url,
        )
    )


def require_webhook_url():
    url = read_webhook_url()
    if not url:
        raise BotError(
            "설정 읽기",
            f"Webhook 주소가 없어 전송하지 않았습니다. 저장소 루트의 .env에 {ENV_NAME}=(Webhook 주소) 한 줄을 넣어 주세요.",
        )
    if not is_webhook_url(url):
        raise BotError(
            "설정 읽기",
            f"{ENV_NAME} 값이 Discord Webhook 주소 형식이 아니어서 전송하지 않았습니다. .env의 주소를 확인하세요.",
        )
    return url


# ---------------------------------------------------------------- 전송

class NoRedirect(urllib.request.HTTPRedirectHandler):
    """메시지가 다른 주소로 다시 보내지지 않도록 주소 이동을 따라가지 않는다."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def redact(text, url):
    """오류 문구에 Webhook 주소나 토큰이 섞여 있으면 가린다."""
    token = url.rstrip("/").rsplit("/", 1)[-1]
    text = text.replace(url, "(숨김)").replace(token, "(숨김)")
    return re.sub(r"https?://\S*webhooks\S*", "(숨김)", text)


def read_error_body(error):
    """Discord가 보낸 오류 설명을 읽는다. 읽을 수 없으면 빈 사전."""
    try:
        body = json.loads(error.read().decode("utf-8"))
        return body if isinstance(body, dict) else {}
    except Exception:
        return {}


def http_error_message(error, url):
    """HTTP 오류 번호별로 원인과 해결 방법을 설명한다."""
    code = error.code
    body = read_error_body(error)
    detail = redact(str(body.get("message") or error.reason), url)[:200]
    head = f"전송 실패 - HTTP {code}: {detail}\n"
    if code in (401, 404):
        return head + "원인: Webhook 주소가 틀렸거나 삭제되었습니다. 해결: Discord 채널 설정에서 새 웹후크를 만들어 .env의 주소를 바꾸세요."
    if code == 429:
        wait = error.headers.get("Retry-After") or body.get("retry_after")
        wait_text = f"약 {wait}초 뒤" if wait else "잠시 뒤(대기 시간 안내 없음)"
        return head + f"원인: 요청 제한. 자동으로 다시 보내지 않습니다. 해결: {wait_text}에 직접 다시 실행하세요."
    if code >= 500:
        return head + "전송 여부가 불확실합니다. 자동으로 다시 보내지 않으니 Discord 채널을 먼저 확인하세요."
    if code == 403:
        return head + "원인: 접근이 거부되었습니다. 해결: 웹후크와 채널 설정을 확인하세요."
    return head + "원인: Discord가 요청을 받아들이지 않았습니다. 해결: 위 오류 설명을 확인하세요."


def send(payload, url):
    """메시지를 딱 한 번 보낸다. 어떤 경우에도 자동으로 다시 보내지 않는다."""
    # wait=true: Discord가 저장한 메시지를 돌려받아 필드 수를 확인한다.
    request = urllib.request.Request(
        url.rstrip("/") + "?wait=true",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8", "User-Agent": USER_AGENT},
        method="POST",
    )
    try:
        with OPENER.open(request, timeout=20) as response:
            status = response.status
            try:
                body = response.read()
            except Exception:
                body = b""  # 상태 코드는 성공이지만 응답 내용은 확인하지 못함
    except urllib.error.HTTPError as error:
        raise BotError("전송", http_error_message(error, url)) from None
    except Exception as error:
        # 오류 내용에 주소가 담길 수 있어 오류 종류만 알린다.
        reason = getattr(error, "reason", error)
        raise BotError(
            "전송",
            f"전송 여부가 불확실합니다(오류 종류: {type(reason).__name__}). "
            "자동으로 다시 보내지 않습니다. Discord 채널을 확인한 뒤, 인터넷 연결을 점검하세요.",
        ) from None

    if status not in (200, 204):
        raise BotError("전송", f"예상하지 못한 응답 HTTP {status}. 전송 여부를 Discord 채널에서 확인하세요.")
    print(f"전송 요청 성공: HTTP {status}")

    try:
        embeds = json.loads(body.decode("utf-8"))["embeds"]
        counts = (len(embeds), len(embeds[0]["fields"]))
    except (UnicodeDecodeError, ValueError, KeyError, IndexError, TypeError):
        print("Discord 응답에서 필드 수는 확인하지 못했습니다.")
    else:
        if counts != (1, ITEM_COUNT):
            raise BotError("전송 후 확인", f"Discord가 저장한 메시지가 다릅니다: Embed {counts[0]}개, 필드 {counts[1]}개")
        print(f"Discord 응답 확인: Embed {counts[0]}개, 필드 {counts[1]}개")
    print("화면 표시는 아직 확인되지 않았습니다. Discord 채널에서 5건이 모두 보이는지 확인해 주세요.")


# ---------------------------------------------------------------- 실행

def main(argv=None):
    # Windows 터미널에서 한글이 깨지지 않도록 UTF-8로 출력한다.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")

    # allow_abbrev=False: --se 같은 줄임말로는 전송되지 않게 한다.
    parser = argparse.ArgumentParser(description="collected.json을 Discord로 보냅니다.", allow_abbrev=False)
    parser.add_argument("--send", action="store_true", help="실제로 전송 (없으면 미리보기)")
    args = parser.parse_args(argv)

    try:
        data = load_data()
        payload = build_payload(data)
        check_payload(payload, data)
        print_preview(payload)
        if not args.send:
            configured = is_webhook_url(read_webhook_url())
            print(f"Webhook 설정: {'형식 확인됨' if configured else '없거나 형식이 맞지 않음 (.env를 확인하세요)'}")
            print("미리보기만 실행했습니다. 실제로 보내려면 --send를 붙이세요.")
            return 0
        send(payload, require_webhook_url())
    except BotError as error:
        print(f"실패 {error}", file=sys.stderr)
        return 1
    except Exception as error:
        # 예상하지 못한 오류도 주소가 노출되지 않도록 종류만 출력한다.
        print(f"실패 [알 수 없는 단계] 오류 종류: {type(error).__name__}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
