# GitHub Required Check Doctor

[English](README.md) · 한국어

GitHub.com에서 PR에 필요한 상태 검사가 계속 대기할 때 어떤 검사에서 멈췄는지 찾습니다. 브랜치 규칙의 이름·GitHub App과 실제 체크 실행·커밋 상태를 대조합니다. 문서만 고친 PR에서 백엔드 경로에만 실행되는 워크플로가 필수로 지정된 경우가 한 예입니다. 진단 결과에는 누락된 검사 이름과 가능한 원인이 함께 표시됩니다.

## 소스 받기와 설치

아래 예제를 따라 하려면 저장소를 복제하고 해당 폴더로 이동하세요.

```sh
git clone https://github.com/Xixn2/gh-required-check-doctor.git
cd gh-required-check-doctor
```

다른 프로젝트에서 쓰려면 [Releases](https://github.com/Xixn2/gh-required-check-doctor/releases)에서 `gh_required_check_doctor-0.2.0-py3-none-any.whl` 파일을 받은 뒤 내려받은 폴더에서 다음 명령을 실행하세요. Python 3.10 이상의 가상 환경에서 실행하세요.

```sh
python -m pip install gh_required_check_doctor-0.2.0-py3-none-any.whl
```

## 인증 없이 예제 재현하기

소스 폴더에서 다음 명령을 실행하세요. Windows PowerShell에서는 활성화 명령 대신 `.\.venv\Scripts\Activate.ps1`을 사용하세요.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install .
gh-required-check-doctor --snapshot examples/path-filter.json
```

예제는 종료 코드 1과 함께 다음 결과를 냅니다. 첫 줄에서 누락된 검사를, 둘째 줄에서 살펴볼 워크플로를 확인하세요.

```text
MISSING backend-tests (head) — no check run or commit status reported this name
  Possible cause: .github/workflows/backend.yml: paths filter excludes the changed paths
```

[예제 스냅샷](examples/path-filter.json)은 `requirements`에 필수 이름과 App ID, `head`와 `merge`에 각 커밋에서 관찰한 상태를 담습니다. JSON 결과는 `checks`, `requirements_complete`, `warnings`, `exit_code`를 함께 읽으세요.

## 열린 PR에서 근거 수집하기

`gh api --paginate --slurp`를 지원하는 GitHub CLI에 로그인하세요. `OWNER/REPO`와 `42`를 실제 저장소·열린 PR 번호로 바꿉니다.

```sh
gh-required-check-doctor --repo OWNER/REPO --pr 42 --save evidence.json
gh-required-check-doctor --snapshot evidence.json --json
```

도구는 `gh`를 통해 GET 요청을 보냅니다. 저장소 규칙과 기존 브랜치 보호 설정, PR 헤드와 테스트 병합 커밋, 체크의 GitHub App ID, 각 커밋 상태의 최신 결과를 읽습니다. 필수 검사 이름이 발견되지 않으면 변경 파일과 워크플로 정의도 조회합니다. `--save`는 새 파일을 만들므로 기존 경로가 있다면 다른 이름을 사용하세요. 스냅샷을 공유하기 전에 저장소 정보, 검사 이름, 워크플로 경로를 확인하세요.

## 종료 코드와 판정 범위

| 코드 | 의미 |
| --- | --- |
| 0 | 확인한 필수 검사가 모두 통과했거나, 규칙을 전부 읽은 결과 지정된 검사가 없습니다. |
| 1 | 필수 검사 중 누락, 진행 중 또는 실패 상태가 있습니다. |
| 2 | 인자·스냅샷이 잘못됐거나 수집 중 오류가 발생했습니다. |
| 3 | 필요한 근거가 부족하거나 보고 주체 또는 상태를 확인할 수 없습니다. |

`success`, `neutral`, `skipped`인 체크는 일치하는 요구사항을 충족합니다. 특정 App이 지정된 검사에서는 보고 주체까지 확인합니다. 테스트 병합 커밋의 관찰값이 있으면 그 커밋을 평가합니다. GitHub가 병합 커밋을 갱신하는 동안에는 갱신 뒤 다시 실행하세요.

필수 리뷰, 충돌, 병합 대기열 등은 별도로 확인하세요. 워크플로 분석은 고정된 작업 이름과 순서가 있는 `*`, `**`, 제외 경로를 다룹니다. 동적 작업 이름, 재사용 워크플로, 복잡한 패턴, 일부만 제공된 변경 목록은 직접 검사해야 합니다.

## 브라우저와 휴대폰에서 보기

```sh
gh-required-check-doctor web
gh-required-check-doctor web --snapshot evidence.json
gh-required-check-doctor web --repo OWNER/REPO --pr 42
```

위 세 명령 중 하나를 선택하고 터미널에 표시되는 주소를 여세요. 기본 포트는 8765입니다. JSON 붙여넣기는 JavaScript 없이도 동작하고 파일 선택에는 JavaScript가 필요합니다. 실제 PR은 서버 시작 시 한 번 읽습니다.

같은 신뢰 네트워크의 휴대폰에서는 컴퓨터에서 `gh-required-check-doctor web --bind 0.0.0.0`을 실행한 뒤 컴퓨터의 LAN IP와 포트로 접속하세요. 접근 가능한 사람은 미리 불러온 데이터도 볼 수 있습니다. 공유 서버에서는 프록시에 TLS와 접근 제어를 설정하세요. Ctrl+C로 종료합니다.

## 개발과 제보

```sh
python -m pip install -e '.[dev]'
ruff check .
ruff format --check .
mypy src
python -m unittest discover -s tests -v
python -m build
```

잘못된 판정을 발견하면 익명화한 최소 스냅샷과 기대한 결과를 첨부해 주세요. 테스트는 페이지네이션, App 고정, 상태 갱신, 테스트 병합 커밋과 경로 필터 순서, 제한된 권한을 다룹니다.

[MIT 라이선스 원문](LICENSE) · [한국어 참고 번역](LICENSE.ko.md)
