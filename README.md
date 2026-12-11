# ☕ 커피 뉴스 스탠드

매일 아침 영문 커피 뉴스를 모아 한국어로 번역·요약하고, 음성 브리핑(MP3)과 함께 텔레그램으로 보내 줍니다.
지난 뉴스는 나만의 웹 뉴스 스탠드(GitHub Pages)에서 볼 수 있습니다. **켜져 있는 PC는 필요 없습니다.**

```
GitHub Actions (매일 07:40 KST)
  ├─ RSS 수집        Daily Coffee News, Perfect Daily Grind, Barista Magazine, Fresh Cup, BeanScene, Google 뉴스
  ├─ 번역·요약        Claude API → 한국어 제목·요약·핵심 포인트 + 라디오 원고
  ├─ 음성 생성        edge-tts (무료, 한국어 뉴럴 음성) → MP3
  ├─ 저장            docs/ 에 커밋 → GitHub Pages 웹페이지 자동 갱신
  └─ 텔레그램 발송     기사 목록 + 웹페이지 링크 + 음성 파일
```

## 처음 설정하기

### 1. GitHub 저장소 만들기
**공개(Public) 저장소**로 만들고 이 폴더를 올립니다.
- API 키는 코드가 아니라 Secrets에 저장하므로 공개 저장소여도 노출되지 않습니다.
- 비공개 저장소에서 GitHub Pages를 쓰려면 유료 플랜이 필요합니다.

### 2. 텔레그램 봇 만들기
1. 텔레그램에서 **@BotFather** 를 찾아 `/newbot` → 이름과 아이디를 정하면 **봇 토큰**을 줍니다.
2. 새로 만든 봇과 대화를 열고 아무 메시지나 보냅니다 (예: `안녕`).
3. 내 **chat_id** 확인:
   ```bash
   TELEGRAM_BOT_TOKEN=봇토큰 python -m newsbot chat-id
   ```
   또는 브라우저에서 `https://api.telegram.org/bot<봇토큰>/getUpdates` 를 열고 `"chat":{"id": 숫자` 부분을 확인합니다.

### 3. Secrets 등록
저장소 → **Settings → Secrets and variables → Actions → New repository secret**

| 이름 | 값 |
|---|---|
| `ANTHROPIC_API_KEY` | Claude API 키 ([console.anthropic.com](https://console.anthropic.com) 에서 발급) |
| `TELEGRAM_BOT_TOKEN` | BotFather 가 준 봇 토큰 |
| `TELEGRAM_CHAT_ID` | 위에서 확인한 숫자 |

`ANTHROPIC_API_KEY` 가 없어도 동작합니다. 이 경우 구글 무료 번역으로 제목과 본문을 번역합니다(요약·중요도 정렬은 없음). 키가 있어도 기사 본문 번역은 구글 무료 번역을 씁니다.

원/달러 환율과 아라비카 커피 선물 시세는 Yahoo Finance 일별 종가를 매일 `docs/data/market.json` 에 저장합니다. 기사 본문은 원문 페이지에서 가져와 번역하므로 **개인 열람용**으로만 쓰세요(페이지는 검색엔진 수집을 막아 두었습니다).

### 4. GitHub Pages 켜기
저장소 → **Settings → Pages** → Source: **Deploy from a branch** → Branch: `main` / 폴더: **`/docs`** → Save

잠시 후 `https://<내아이디>.github.io/<저장소이름>/` 에서 뉴스 스탠드가 열립니다.
휴대폰 브라우저에서 **홈 화면에 추가**하면 앱처럼 쓸 수 있습니다.

### 5. 첫 실행
저장소 → **Actions → 커피 뉴스 브리핑 → Run workflow**
몇 분 뒤 텔레그램으로 뉴스와 음성 파일이 도착합니다. 이후로는 매일 아침 자동으로 실행됩니다.

## 운전 중에 듣기
- **텔레그램**: 함께 온 음성 파일을 누르면 화면을 꺼도 계속 재생됩니다.
- **웹페이지**: 큰 재생 버튼으로 브리핑을 듣고 속도(1.0×·1.25×·1.5×)를 바꿀 수 있습니다. 잠금 화면에서도 제어할 수 있습니다.
- 기사마다 있는 🔊 **듣기** 버튼은 기기 음성으로 해당 기사만 읽어 줍니다.

## 바꾸고 싶을 때 (`config.yml`)
- **뉴스 소스**: `feeds` 목록에 RSS 주소를 추가하거나 뺍니다.
- **기사 수**: `max_articles`
- **목소리**: `tts_voice` (`ko-KR-SunHiNeural` 여성, `ko-KR-InJoonNeural` 남성), 말 빠르기는 `tts_rate`
- **모델**: `model` (기본 `claude-opus-5-5`). 비용을 줄이려면 저장소 Variables에 `CLAUDE_MODEL` 을 `claude-sonnet-5-5` 나 `claude-haiku-5-5` 로 설정합니다.
- **받는 시간**: `.github/workflows/daily-news.yml` 의 `cron` (UTC 기준, 한국 시간 -9시간)

## 비용
- GitHub Actions, Pages, 텔레그램, edge-tts: 무료
- Claude API: 하루 기사 12건 기준 Opus 5.5 는 약 0.1~0.2달러, Sonnet 5.5 는 그 절반 정도입니다.

## 로컬에서 실행해 보기
```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
ANTHROPIC_API_KEY=... .venv/bin/python -m newsbot build
python3 -m http.server -d docs 8000   # http://localhost:8000
```

## 폴더 구조
```
newsbot/        수집·번역·음성·텔레그램 코드 (Python)
docs/           웹 뉴스 스탠드 (GitHub Pages)
  data/         날짜별 뉴스 JSON
  audio/        날짜별 음성 브리핑 MP3 (최근 30일 보관)
state/seen.json 이미 보낸 기사 기록 (중복 방지)
config.yml      설정
```

> 영문 기사를 AI로 번역·요약한 개인용 브리핑입니다. 원문 저작권은 각 매체에 있으며, 자세한 내용은 원문 링크에서 확인하세요.
