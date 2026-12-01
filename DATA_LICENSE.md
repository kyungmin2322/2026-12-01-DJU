# 수집 데이터 출처와 이용 조건

## 수집처

- 이름: 한국어 위키백과
- 문서: [2026년 한국시리즈](https://ko.wikipedia.org/wiki/2026%EB%85%84_%ED%95%9C%EA%B5%AD%EC%8B%9C%EB%A6%AC%EC%A6%88)
- robots.txt: https://ko.wikipedia.org/robots.txt
- 확인일: 2026-12-01

## 확인한 이용 조건

- robots.txt는 이 프로그램의 User-Agent로 위 문서 경로를 가져오는 것을 허용합니다.
- 문서 HTML만 가져오며 `/w/api.php`는 사용하지 않습니다.
- 문서에 크리에이티브 커먼즈 저작자표시-동일조건변경허락 4.0 표시가 있습니다.

## 라이선스

[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.ko)

- 출처: 한국어 위키백과 「2026년 한국시리즈」 문서 기여자
- 변경 사항: 요약 표의 1~5차전에서 날짜, 팀, 점수, 구장을 뽑아 JSON으로 재구성하고, 점수로 승리 팀을 계산했습니다.
- `collected.json`의 데이터를 다시 배포할 때에도 CC BY-SA 4.0을 따릅니다. 이 저장소의 LICENSE는 수집 데이터에 적용되지 않습니다.

## 이 프로그램이 지키는 규칙

- 프로그램 이름과 저장소 주소를 담은 User-Agent를 사용합니다.
- 요청은 하나씩 보내고 문서를 캐시합니다. 429는 Retry-After만큼 기다려 한 번만 다시 시도하고, 403이면 멈춥니다.
