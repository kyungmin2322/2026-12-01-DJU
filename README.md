# 나의 포트폴리오 (C&C 오픈세션 실습)

GDGoC 대전대학교 Collect & Create(C&C) 2026 오픈세션 실습 저장소입니다.

- **1차 실습**: 템플릿 하나를 골라 `docs` 폴더에 포트폴리오 웹사이트를 만들고, GitHub Pages로 배포합니다.
- **2차 실습**: 웹에서 정보를 모아 Discord로 알림을 보내는 프로그램과 GitHub Actions 워크플로를 추가합니다.

실습 방법은 운영진이 공유한 실습 자료를 따라 주세요.

## KBO 경기 결과 Discord 알림

2026 KBO 한국시리즈 1~5차전 결과를 모아 Discord 채널로 보내는 프로그램입니다.

- **수집처**: 한국어 위키백과 [2026년 한국시리즈](https://ko.wikipedia.org/wiki/2026%EB%85%84_%ED%95%9C%EA%B5%AD%EC%8B%9C%EB%A6%AC%EC%A6%88) 문서 (CC BY-SA 4.0, [이용 조건](DATA_LICENSE.md))
- **한계**: 위키 데이터이며, KBO 공식 기록과는 따로 대조하지 않았습니다.
- **흐름**: `collector.py`(수집) → `collected.json`(저장) → `discord_bot.py`(전송)
- **확인한 결과**: [TEST_REPORT.md](TEST_REPORT.md)

### 로컬 실행

Python 3.12에서 확인했습니다. 외부 라이브러리는 필요 없습니다. 저장소 폴더에서 PowerShell로 실행합니다.

처음 한 번, 한글 출력을 위한 설정:

```powershell
[Console]::OutputEncoding = [Text.Encoding]::UTF8; $env:PYTHONUTF8='1'
```

수집(캐시가 있으면 다시 요청하지 않음, 새로 가져올 때만 `--refresh`):

```powershell
python collector.py
```

메시지 미리보기(보내지 않음):

```powershell
python discord_bot.py
```

실제 전송(실행할 때마다 메시지가 하나씩 전송됨):

```powershell
python discord_bot.py --send
```

로컬 전송에는 저장소 루트의 `.env` 파일에 `DISCORD_WEBHOOK_URL=(Webhook 주소)` 한 줄이 필요합니다. `.env`는 커밋하지 않습니다.

### GitHub Secrets 등록

1. GitHub 저장소의 **Settings → Secrets and variables → Actions**로 이동합니다.
2. **New repository secret**을 누릅니다.
3. Name에 `DISCORD_WEBHOOK_URL`, Secret에 Webhook 주소만 넣고(`DISCORD_WEBHOOK_URL=`과 따옴표는 제외) **Add secret**을 누릅니다.

### Actions 수동 실행

Actions는 GitHub에 올라간 `collected.json`을 그대로 보내며 다시 수집하지 않습니다. 내용을 바꾸려면 수집한 뒤 Commit·Push해야 합니다.

1. 저장소의 **Actions** 탭에서 **Discord 알림**을 선택합니다.
2. **Run workflow**를 누르고 브랜치 `main`을 확인한 뒤 **Run workflow**를 한 번 누릅니다.
3. 실행 항목을 열어 **Discord로 전송** 단계의 로그를 확인합니다.
4. Discord 채널에 5건이 모두 보이는지 확인합니다.

`Run workflow`나 `Re-run jobs`를 누를 때마다 메시지가 새로 전송됩니다. 예약 실행은 없습니다.

### 자주 나는 오류

| 증상 | 해결 |
| --- | --- |
| Actions 탭에 **Discord 알림**이 없음 | `.github/workflows/notify.yml`이 `main` 브랜치에 Push됐는지 확인 |
| `Webhook 주소가 없어 전송하지 않았습니다` | 로컬은 `.env`, Actions는 Repository secret `DISCORD_WEBHOOK_URL` 확인 (Environment secret이 아님) |
| `Discord Webhook 주소 형식이 아니어서` | 값에 `DISCORD_WEBHOOK_URL=`, 따옴표, 다른 글자가 섞였는지 확인 |
| `HTTP 401` 또는 `HTTP 404` | Discord에서 새 웹후크를 만들고 `.env`와 Secret의 값을 교체 |
| `HTTP 429` | 안내된 시간이 지난 뒤 직접 다시 실행 (자동 재전송 없음) |
| `전송 여부가 불확실합니다` | 채널에 메시지가 왔는지 먼저 확인하고, 없을 때만 다시 실행 |
| `collected.json이 없습니다` | `collected.json`이 Commit·Push됐는지 확인 |
| 수집할 때 `403 접근 거부` | 반복해서 실행하지 말고 중단 후 수집처 이용 조건 확인 |
| PowerShell에서 한글이 깨짐 | 위의 UTF-8 설정 명령을 먼저 실행 |

## 포트폴리오 템플릿

1차 실습 2단계에서 아래 네 가지 중 하나를 고릅니다. 내용 칸은 모두 같고, 배치와 분위기가 다릅니다.

| terminal | sticker |
| --- | --- |
| ![terminal](.agents/skills/portfolio/templates/terminal/preview.png) | ![sticker](.agents/skills/portfolio/templates/sticker/preview.png) |
| 터미널 세션처럼 명령과 출력이 이어지는 배치 | 크기가 다른 타일과 스티커 카드 |

| magazine | sidebar |
| --- | --- |
| ![magazine](.agents/skills/portfolio/templates/magazine/preview.png) | ![sidebar](.agents/skills/portfolio/templates/sidebar/preview.png) |
| 신문 1면처럼 제호와 여러 단 기사 | 왼쪽 프로필 고정, 오른쪽 내용 스크롤 |

## 폴더 구조

```text
.
├── docs/                      # GitHub Pages로 공개되는 사이트 (처음에는 .nojekyll만 있음)
├── .agents/skills/
│   ├── portfolio/             # 템플릿 4종과 채우는 방법 (AI 에이전트용)
│   └── deploy-pages/          # "페이지 배포해줘" 순서 (AI 에이전트용)
├── .github/workflows/
│   └── notify.yml             # Discord 알림 수동 실행 워크플로
├── prompts/                   # 2차 실습에서 사용한 프롬프트
├── collector.py               # 정보 수집
├── collected.json             # 수집 결과
├── discord_bot.py             # Discord 알림
├── requirements.txt           # 필요한 라이브러리 (현재 없음)
├── DATA_LICENSE.md            # 수집 데이터의 출처와 라이선스
├── TEST_REPORT.md             # 단계별 검증 결과
├── AGENTS.md                  # AI 에이전트가 먼저 읽는 공통 규칙
└── .env.example               # 2차 실습에서 쓰는 설정 예시
```

## 라이선스

[LICENSE](LICENSE)(MIT)는 템플릿 코드에 적용돼요. 내가 쓴 소개·프로젝트 내용의 권리는 나에게 있고, 원하면 LICENSE의 이름을 내 이름으로 바꿔도 돼요.

템플릿 색 일부는 Hallmark 테마를 참고했습니다. 자세한 내용은 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)를 보세요.

수집한 데이터(`collected.json`)에는 MIT가 아니라 [DATA_LICENSE.md](DATA_LICENSE.md)의 조건이 적용됩니다.

다음 과제: 예약 실행으로 매일 자동 알림 받기 (수집처 이용 조건 확인 후)
