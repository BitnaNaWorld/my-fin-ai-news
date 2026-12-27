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
    """구글 뉴스 RSS URL 생성 도우미"""
    return f"https://news.google.com/rss/search?q={quote(query)}&hl=ko&gl=KR&ceid=KR:ko"

def format_pub_date(entry):
    """RSS 발행일을 MM.DD 형식으로 변환"""
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if parsed:
        dt = datetime(*parsed[:6], tzinfo=timezone.utc).astimezone(KST)
        return dt.strftime("%m.%d")
    return datetime.now(KST).strftime("%m.%d")

# 1. 수집할 RSS 피드 목록
RSS_FEEDS = {
    "글로벌 AI (TechCrunch)": {
        "url": "https://techcrunch.com/category/artificial-intelligence/feed/",
        "limit": 10
    },
    "글로벌 AI (The Verge)": {
        "url": "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
        "limit": 8
    },
    "국내 테크 (GeekNews)": {
        "url": "https://news.hada.io/rss/news",
        "limit": 10
    },
    "국내 AI·자동화 뉴스": {
        "url": google_news_rss("(생성형AI OR AI에이전트 OR LLM OR 업무자동화 OR 금융AI)"),
        "limit": 8
    },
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

def fetch_recent_news():
    """각 RSS에서 최신 기사 제목, 링크, 발행일, 요약을 수집"""
    articles = []
    seen_links = set()

    for source_name, cfg in RSS_FEEDS.items():
        limit = cfg.get("limit", 8)
        if "primary" in cfg:
            feed = feedparser.parse(cfg["primary"])
            if not feed.entries:
                feed = feedparser.parse(cfg["fallback"])
        else:
            feed = feedparser.parse(cfg["url"])

        for entry in feed.entries[:limit]:
            link = entry.get("link", "")
            if not link or link in seen_links:
                continue
            seen_links.add(link)
            articles.append({
                "source": source_name,
                "title": entry.get("title", ""),
                "published_at": format_pub_date(entry),
                "link": link,
                "snippet": entry.get("summary", "")[:250]
            })
    return articles

def generate_briefing(articles):
    """AI 트렌드 + 자본시장 중심 30개 브리핑 생성"""
    prompt = f"""
    당신은 펀드 사무관리회사 현업 전문가(기준가 검증·보고서·운용지원 담당)가 최신 AI 트렌드와 자본시장 동향을 빠르게 따라갈 수 있도록 돕는 AI 비서입니다.
    아래 수집된 기사 목록에서 중복과 노이즈를 제외하고 **최대 30개(최소 25개 이상)**의 기사를 엄선해 주세요.

    [배치 순서 및 비율 - 반드시 준수]
    1. 앞쪽(id 1~14): "AI트렌드" 및 "AI자동화" 최신 기사 (오늘의 LEAD STORY 1건 포함)
    2. 중간(id 15~26): "자본시장" 최신 기사 (자산운용, 펀드, ETF, 채권, 증권, 기관투자자 동향)
    3. 맨 뒤(id 27~30): "법규참고" 기사 3~4건 (금융투자업규정, 공시·보고 서식, IFRS 등 핵심만 참고용으로 배치)

    [제외 대상(노이즈)]
    - 비금융 관세, 공공기관 조달·예타, 서민금융(적금·중금리대출), 단순 행사·인사·교육, 개별 기업 감리 제재 및 단순 인허가 공고.

    각 기사를 다음 JSON 배열 형식으로 가공해 주세요:
    - id: 1부터 순서대로 번호
    - category: "AI트렌드", "AI자동화", "자본시장", "법규참고" 중 택 1
    - source: 기사 출처명 (예: TechCrunch, GeekNews, 자본시장뉴스, 연합인포맥스, 더벨, 금융감독원 등)
    - published_at: 입력된 기사의 published_at 값 그대로 유지 (예: "12.27")
    - read_time: 원문·요약 분량 기준 예상 읽기 시간 ("약 1분", "약 2분", "약 3분" 중 택 1)
    - title_ko: 신문 헤드라인처럼 명확한 한국어 제목
    - summary: 핵심 내용 2문장 이내 간결한 요약
    - insight: 금융 현업(기준가·보고서·운용지원) 또는 AI 업무 활용 관점에서의 시사점 1문장
    - checkpoints: 실무에서 참고하거나 알아둘 포인트 2개 (짧은 문자열 배열)
    - url: 원문 링크
    - is_lead: 전체 중 가장 주목할 만한 AI 또는 자본시장 기사 1개만 true, 나머지는 false

    수집된 기사 목록:
    {json.dumps(articles, ensure_ascii=False)}
    """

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

# 실행 및 결과 저장
raw_articles = fetch_recent_news()
print(f"총 {len(raw_articles)}개의 원시 기사를 수집했습니다. AI 분석 중...")

briefing_data = {
    "updated_at": datetime.now(KST).strftime("%Y.%m.%d %H:%M KST"),
    "articles": generate_briefing(raw_articles)
}

with open("news.json", "w", encoding="utf-8") as f:
    json.dump(briefing_data, f, ensure_ascii=False, indent=2)

print(f"완료! 총 {len(briefing_data['articles'])}건의 기사가 news.json에 저장되었습니다.")
