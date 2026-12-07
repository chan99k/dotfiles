# decision-gate

PR 의 추가된 줄을 확률 분류 API(Decisions)로 점검한다. 판단은 모델이, 결정은 코드가 한다.

```
diff(추가된 줄) -> 정규식 검사 -> 어댑터(google | openai) -> 임계값 판정 -> Actions 요약
                      |
                      +-- 걸리면 모델로 보내지 않고 실패
```

## 동작

| 단계 | 내용 | 실패 시 |
|---|---|---|
| 정규식 | 토큰, 개인 키, 개인 트래커 식별자 패턴. 값은 출력하지 않는다 | 실패(종료 코드 1) |
| 모델 | `questions.json` 의 yes/no 질문 4개 | 경고만(종료 코드 0), 시범 기간 |
| 호출 실패, 거부 | 통과로 치지 않고 `unknown` 으로 표시 | 경고만 |

임계값(p yes): 0.7 이상 warn, 0.3 이상 review, 미만 ok. 환경 변수 `DECISION_WARN`, `DECISION_REVIEW` 로 바꾼다.
시범 기간이 끝나면 라벨 데이터로 임계값을 맞춘 뒤 막는 게이트로 올릴지 정한다.

## PR 본문 체크리스트 자동 체크

저장소마다 체크리스트가 다르므로 항목 문구는 PR 템플릿이, 항목과 질문의 연결은 그 저장소의
`.github/decision-gate/checklist.json` 이 가진다. 이 파일이 없는 저장소는 이 기능을 건너뛴다.

| 필드 | 뜻 |
|---|---|
| `rules[].match` | PR 본문 `- [ ]` 줄에 들어 있는 문구. 연결 안 된 항목은 건드리지 않는다 |
| `rules[].questions` | 이 항목을 판정할 질문 이름. 모두 p(yes)가 `max_p`(기본 0.2) 미만이면 자동 체크 |
| `rules[].or_files_changed` | 질문이 높게 나와도 이 파일이 함께 바뀌었으면 체크 (예: Brewfile) |
| `rules[].requires_clean_prefilter` | 정규식 검사가 깨끗해야 체크 |
| `questions` | 기본 질문 외에 이 저장소가 추가하는 질문 |

- 자동 체크는 `[ ]` 를 `[x]` 로 바꾸는 방향만 한다. 이미 체크된 항목을 풀지 않는다
- 체크하지 않은 항목은 PR 코멘트 한 개(`<!-- decision-gate -->` 표시)에 근거와 함께 갱신해서 적는다
- 모델 응답이 없거나 거부되면 `unknown` 이고, 체크하지 않는다
- 호출하는 저장소의 caller 워크플로에는 `pull-requests: write` 권한이 필요하다
- 본문은 사람이 쓴 신뢰할 수 없는 데이터라 모델에 보내지 않는다. 판정 입력은 diff 와 변경 파일 목록뿐이다
- 사람이 같은 순간에 본문을 수정하면 나중에 쓴 쪽이 이긴다

## 키 등록

값은 대화나 파일에 남기지 않고, 맥에서 직접 등록한다.

```bash
gh secret set GEMINI_API_KEY --repo chan99k/dotfiles
gh secret set OPENAI_API_KEY --repo chan99k/dotfiles   # openai 를 쓸 때만
```

키가 없으면 모델 점검은 건너뛴다(정규식 검사는 계속 돈다). 포크 PR 에는 시크릿이 전달되지 않는다.

## 다른 저장소에서 부르기

그 저장소에 `.github/workflows/decision-gate.yml` 을 만들고 아래를 넣는다.

```yaml
name: decision-gate
on: pull_request
permissions:
  contents: read
  pull-requests: write
jobs:
  gate:
    uses: chan99k/dotfiles/.github/workflows/decision-gate.yml@chan99k
    with:
      provider: google
    secrets:
      GEMINI_API_KEY: ${{ secrets.GEMINI_API_KEY }}
```

회사(팀) 저장소는 코드가 외부 API 로 나가므로 쓰지 않는다.

## 데이터 취급

- 무료 Gemini 키는 입력이 제품 개선에 쓰일 수 있다. 정규식을 먼저 돌려 비밀값이 모델로 가지 않게 했지만, 공개 저장소 diff 에만 쓴다.
- 입력은 신뢰할 수 없는 데이터다. diff 안의 문장이 확률을 흔들 수 있어서 모델 판정만으로 막지 않는다.

## 테스트

```bash
cd .github/decision-gate && python3 -m unittest -v
```
