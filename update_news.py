import os
import json
import time
import feedparser
from datetime import datetime, timezone, timedelta
from urllib.parse import quote
from google import genai
from google.genai import types

API_KEY = os.environ["GEMINI_API_KEY"]
client = genai.Client(api_key=API_KEY)
KST = timezone(timedelta(hours=9))

def google_news_rss(query):
    return f"https://news.google.com/rss/search?q={quote(query)}&hl=ko&gl=KR&ceid=KR:ko"

def format_pub_date(entry):
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if parsed:
        dt = datetime(*parsed[:6], tzinfo=timezone.utc).astimezone(KST)
        return dt.strftime("%m.%d")
    return datetime.now(KST).strftime("%m.%d")

def call_gemini_json(prompt):
    """503 과부하 대비 자동 재시도 + 예비 모델 전환"""
    models_to_try = ["gemini-2.5-flash", "gemini-2.5-flash-lite"]
    last_error = None
    for model_name in models_to_try:
        for attempt in range(3):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json"
                    )
                )
                return json.loads(response.text)
            except Exception as e:
                last_error = e
                print(f"[{model_name}] {attempt + 1}회차 실패: {e}")
                time.sleep(15)
    raise last_error

# 1. 메인 브리핑용 RSS 피드
RSS_FEEDS = {
    "글로벌 AI (TechCrunch)": {"url": "https://techcrunch.com/category/artificial-intelligence/feed/", "limit": 10},
    "글로벌 AI (The Verge)": {"url": "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml", "limit": 8},
    "국내 테크 (GeekNews)": {"url": "https://news.hada.io/rss/news", "limit": 10},
    "국내 AI·자동화 뉴스": {"url": google_news_rss("(생성형AI OR AI에이전트 OR LLM OR 업무자동화 OR 금융AI)"), "limit": 8},
    "자본시장뉴스": {
        "primary": "https://www.jabon.co.kr/rss/S1N1.xml",
        "fallback": google_news_rss("site:jabon.co.kr"),
        "limit": 10
    },
    "자본시장·운용 전문지": {
        "url": google_news_rss(
            "(site:news.einfomax.co.kr OR site:thebell.co.kr OR site:dealsite.co.kr OR site:investchosun.com) "
            "(펀드 OR 자산운용 OR ETF OR 사무관리 OR 기준가 OR 채권 OR 대체투자)"
        ),
        "limit": 12
    },
    "금융법규 참고": {
        "url": google_news_rss(
            "(site:fsc.go.kr OR site:fss.or.kr OR site:kofia.or.kr OR 금융위원회 OR 금융감독원) "
            "(금융투자업규정 OR 시행세칙 OR 업무보고서 OR 공시서식 OR IFRS)"
        ),
        "limit": 5
    },
}

# 2. 주요 자산운용사 동향 전용 RSS 피드
AM_FEEDS = {
    "대형 운용사 동향": google_news_rss("(삼성자산운용 OR 미래에셋자산운용 OR KB자산운용 OR 한국투자신탁운용) (ETF OR 펀드 OR 전략 OR 보수 OR 수탁고 OR AI)"),
    "중견·특화 운용사 동향": google_news_rss("(신한자산운용 OR 한화자산운용 OR 키움투자자산운용 OR 타임폴리오자산운용 OR NH아문디) (ETF OR 펀드 OR 신상품 OR 대체투자)"),
}

def fetch_feeds(feed_dict, default_limit=8):
    items, seen = [], set()
    for source_name, cfg in feed_dict.items():
        if isinstance(cfg, str):
            feed = feedparser.parse(cfg)
            limit = default_limit
        elif "primary" in cfg:
            feed = feedparser.parse(cfg["primary"])
            if not feed.entries:
                feed = feedparser.parse(cfg["fallback"])
            limit = cfg.get("limit", default_limit)
        else:
            feed = feedparser.parse(cfg["url"])
            limit = cfg.get("limit", default_limit)

        for entry in feed.entries[:limit]:
            link = entry.get("link", "")
            if not link or link in seen:
                continue
            seen.add(link)
            items.append({
                "source": source_name,
                "title": entry.get("title", ""),
                "published_at": format_pub_date(entry),
                "link": link,
                "snippet": entry.get("summary", "")[:250]
            })
    return items

def generate_main_briefing(articles):
    prompt = f"""
    당신은 펀드 사무관리회사 현업 전문가(기준가 검증·보고서·운용지원 담당)가 최신 AI 트렌드와 자본시장 동향을 빠르게 따라갈 수 있도록 돕는 AI 비서입니다.
    아래 수집된 기사 목록에서 중복과 노이즈를 제외하고 **최대 30개(최소 25개 이상)**의 기사를 엄선해 주세요.

    [배치 순서 및 비율]
    1. 앞쪽(id 1~14): "AI트렌드" 및 "AI자동화" 최신 기사 (오늘의 LEAD STORY 1건 포함)
    2. 중간(id 15~26): "자본시장" 최신 기사 (자산운용, 펀드, ETF, 채권, 증권, 기관투자자 동향)
    3. 맨 뒤(id 27~30): "법규참고" 기사 3~4건

    [제외 대상]
    - 비금융 관세, 공공기관 조달·예타, 서민금융(적금·중금리대출), 단순 행사·인사·교육, 개별 기업 감리 제재 및 단순 인허가 공고.

    각 기사를 다음 JSON 배열 형식으로 가공해 주세요:
    - id: 1부터 순서대로 번호
    - category: "AI트렌드", "AI자동화", "자본시장", "법규참고" 중 택 1
    - source: 기사 출처명
    - published_at: 입력된 기사의 published_at 값 그대로 유지
    - read_time: "약 1분", "약 2분", "약 3분" 중 택 1
    - title_ko: 명확한 한국어 헤드라인
    - summary: 핵심 내용 2문장 이내 간결한 요약
    - insight: 금융 현업 또는 AI 업무 활용 관점의 시사점 1문장
    - checkpoints: 실무 체크포인트 2개 (문자열 배열)
    - url: 원문 링크
    - is_lead: 가장 주목할 만한 1개 기사만 true, 나머지는 false

    수집된 기사 목록:
    {json.dumps(articles, ensure_ascii=False)}
    """
    return call_gemini_json(prompt)

def generate_am_insights(am_articles):
    prompt = f"""
    당신은 펀드 사무관리회사의 경영기획 및 전략 담당 임원 보좌관입니다.
    아래 국내 주요 자산운용사 관련 기사에서 **사무관리회사 경영진(대표이사·전무·이사)과 주주가 꼭 알아야 할 핵심 동향 6개**를 엄선해 분석해 주세요.

    각 항목을 다음 JSON 배열 형식으로 반환하세요:
    - id: 1부터 6까지 숫자
    - am_name: 핵심 운용사명 (예: 미래에셋자산운용, 삼성자산운용, 국내 ETF 업계 등)
    - trend_tag: "신상품·ETF", "보수·수익성", "대체·해외투자", "AI·디지털", "조직·수탁고" 중 택 1
    - published_at: 입력된 기사의 published_at 값 유지
    - title: 명확한 한국어 제목
    - summary: 운용사의 전략·동향 2문장 요약
    - ceo_shareholder_view: [대표이사·주주 관점] 이 동향이 우리 사무관리회사의 수주, 수수료 수익, 시장점유율에 미치는 사업적 기회/위협 (1~2문장)
    - exec_ops_view: [전무·이사 관점] 기준가 검증, 보고서, 운용지원 시스템 및 인력 운영 측면에서 선제적으로 준비해야 할 사항 (1~2문장)
    - url: 원문 링크

    수집된 운용사 기사 목록:
    {json.dumps(am_articles, ensure_ascii=False)}
    """
    return call_gemini_json(prompt)

# 실행 및 저장
raw_main = fetch_feeds(RSS_FEEDS)
raw_am = fetch_feeds(AM_FEEDS, default_limit=8)
print(f"원시 기사 수집 완료 (메인 {len(raw_main)}건 / 운용사 {len(raw_am)}건). AI 분석 중...")

now_kst = datetime.now(KST)
today_str = now_kst.strftime("%Y-%m-%d")

briefing_data = {
    "date": today_str,
    "updated_at": now_kst.strftime("%Y.%m.%d %H:%M KST"),
    "articles": generate_main_briefing(raw_main),
    "am_insights": generate_am_insights(raw_am)
}

# 1) 최신본 저장 (news.json)
with open("news.json", "w", encoding="utf-8") as f:
    json.dump(briefing_data, f, ensure_ascii=False, indent=2)

# 2) 날짜별 아카이브 저장 (archive/YYYY-MM-DD.json)
os.makedirs("archive", exist_ok=True)
archive_path = os.path.join("archive", f"{today_str}.json")
with open(archive_path, "w", encoding="utf-8") as f:
    json.dump(briefing_data, f, ensure_ascii=False, indent=2)

# 3) 아카이브 날짜 목록 갱신 (archive/index.json, 최신순 정렬)
dates = sorted(
    [fn[:-5] for fn in os.listdir("archive") if fn.endswith(".json") and fn != "index.json"],
    reverse=True
)
with open(os.path.join("archive", "index.json"), "w", encoding="utf-8") as f:
    json.dump({"dates": dates}, f, ensure_ascii=False, indent=2)

print(f"완료! {today_str} 기준 메인 {len(briefing_data['articles'])}건, 운용사 {len(briefing_data['am_insights'])}건 저장 및 아카이브 등록됨.")
