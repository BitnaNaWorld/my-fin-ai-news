import os
import json
import feedparser
from datetime import datetime
from urllib.parse import quote
from google import genai
from google.genai import types

API_KEY = os.environ["GEMINI_API_KEY"]
client = genai.Client(api_key=API_KEY)

def google_news_rss(query):
    """구글 뉴스 RSS URL 생성 도우미"""
    return f"https://news.google.com/rss/search?q={quote(query)}&hl=ko&gl=KR&ceid=KR:ko"

# 1. 수집할 RSS 피드 목록 (법규 + 자본시장 전문 매체 + AI 트렌드)
RSS_FEEDS = {
    # [요청 사이트] 자본시장뉴스 (직접 RSS 시도 후 기사 없으면 구글 뉴스로 자동 폴백)
    "자본시장뉴스": {
        "primary": "https://www.jabon.co.kr/rss/S1N1.xml",
        "fallback": google_news_rss("site:jabon.co.kr")
    },
    # [추천 유사 매체] 연합인포맥스·더벨·딜사이트·인베스트조선 (자산운용/펀드/채권/제도)
    "자본시장·운용 전문지": google_news_rss(
        "(site:news.einfomax.co.kr OR site:thebell.co.kr OR site:dealsite.co.kr OR site:investchosun.com) "
        "(펀드 OR 자산운용 OR ETF OR 사무관리 OR 기준가 OR 채권 OR 공시)"
    ),
    # [핵심 법규] 금융위·금감원
    "금융위·금감원 법규": google_news_rss(
        "(site:fsc.go.kr OR site:fss.or.kr OR 금융위원회 OR 금융감독원) "
        "(금융투자업규정 OR 시행세칙 OR 업무보고서 OR 공시서식 OR IFRS OR 자산평가)"
    ),
    # [핵심 법규] 금투협·DART·예탁원
    "금투협·DART·예탁원": google_news_rss(
        "(site:kofia.or.kr OR site:dart.fss.or.kr OR site:ksd.or.kr OR 금융투자협회 OR 한국예탁결제원) "
        "(가이드라인 OR 공시서식 OR 펀드 OR 기준가 OR 연금저축펀드 OR 증권대차)"
    ),
    # [AI·테크 트렌드]
    "글로벌 AI": "https://techcrunch.com/category/artificial-intelligence/feed/",
    "국내 테크": "https://news.hada.io/rss/news",
}

def fetch_recent_news(limit_per_feed=4):
    """각 RSS에서 최신 기사 제목과 링크, 요약을 수집"""
    articles = []
    for source_name, feed_info in RSS_FEEDS.items():
        if isinstance(feed_info, dict):
            feed = feedparser.parse(feed_info["primary"])
            if not feed.entries:
                feed = feedparser.parse(feed_info["fallback"])
        else:
            feed = feedparser.parse(feed_info)

        for entry in feed.entries[:limit_per_feed]:
            articles.append({
                "source": source_name,
                "title": entry.get("title", ""),
                "link": entry.get("link", ""),
                "snippet": entry.get("summary", "")[:300]
            })
    return articles

def generate_briefing(articles):
    """사무관리회사 법규모니터링 + 자본시장 전문지 + AI 트렌드 브리핑 생성"""
    prompt = f"""
    당신은 펀드 사무관리회사(기준가 검증, 운용보고서, 운용지원 시스템 담당) 현업 전문가를 보좌하는 AI 비서입니다.
    아래 수집된 기사 목록에서 오늘 실무자가 반드시 참고해야 할 기사 **정확히 5개**를 엄선하세요.
    (금융 법규·제도 2개 + 자본시장·자산운용 동향 2개 + AI 자동화·테크 트렌드 1개 비율을 권장합니다.)

    [금융·자본시장 선별 기준 - 반드시 준수]
    - 우선 선정(중요): 금융투자업규정 및 시행세칙 개정, K-IFRS(IFRS 18 등) 결산·회계처리, 업무보고서·기업공시서식 작성기준 개정, 펀드 편입 자산 평가(신종자본증권, 증권대차거래 등), 자산운용사·ETF·연금저축펀드·IMA·혁신금융서비스 동향, 디지털 플랫폼/AI 규제 가이드라인.
    - 제외 대상(일반/노이즈): 비금융 관세, 공공기관 조달·예타, 서민금융(적금·중금리대출), 단순 행사·인사·교육·영업실적 통계, 개별 기업 회계감리 제재 및 단순 인허가 공고.

    각 기사를 다음 JSON 배열 형식으로 가공해 주세요:
    - id: 1부터 5까지 숫자
    - category: "금융규제", "자산운용", "AI자동화", "테크트렌드" 중 택 1
    - source: 기사 출처명 (예: 자본시장뉴스, 연합인포맥스, 더벨, 금융감독원, TechCrunch 등)
    - title_ko: 신문 헤드라인처럼 명확한 한국어 제목
    - summary: 핵심 변경사항 및 시장 영향(시행일·조문 포함) 중심의 2~3문장 요약
    - insight: 기준가 검증, 업무보고서/공시 서식, 자산 평가, 운용지원 업무 관점에서 이 기사가 주는 실무 시사점 1~2문장
    - checkpoints: 현업에서 바로 확인해 볼 실무 체크포인트 2개 (문자열 배열)
    - url: 원문 링크
    - is_lead: 오늘 가장 중요도가 높은 1개 기사만 true, 나머지는 false

    수집된 기사 목록:
    {json.dumps(articles, ensure_ascii=False)}
    """

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json"
        )
    )
    return json.loads(response.text)

# 실행 및 결과 저장
raw_articles = fetch_recent_news()
print(f"총 {len(raw_articles)}개의 원시 기사를 수집했습니다. AI 분석 중...")

briefing_data = {
    "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    "articles": generate_briefing(raw_articles)
}

with open("news.json", "w", encoding="utf-8") as f:
    json.dump(briefing_data, f, ensure_ascii=False, indent=2)

print("완료! news.json 파일이 업데이트되었습니다.")
