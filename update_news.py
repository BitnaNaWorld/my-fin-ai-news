# 1. 필요한 라이브러리 설치 (Colab에서 맨 앞에 !를 붙여 실행)
#!pip install -q feedparser google-genai

import json
import feedparser
from datetime import datetime
from google import genai
from google.genai import types

# 2. Gemini API 설정 (발급받은 키 입력)
import os
# 기존: API_KEY = "YOUR_API_KEY"
# 변경: GitHub 금고(Secrets)에서 키를 안전하게 꺼내옴
API_KEY = os.environ["GEMINI_API_KEY"]
client = genai.Client(api_key=API_KEY)

# 3. 수집할 RSS 피드 목록 (금융·자산운용 + AI 기술)
RSS_FEEDS = {
    "금융·AI 규제": "https://news.google.com/rss/search?q=금융+AI+OR+자산운용+AI&hl=ko&gl=KR&ceid=KR:ko",
    "금융당국·제도": "https://news.google.com/rss/search?q=금융위원회+OR+금융감독원+펀드+기준가&hl=ko&gl=KR&ceid=KR:ko",
    "글로벌 AI": "https://techcrunch.com/category/artificial-intelligence/feed/",
    "국내 테크": "https://news.hada.io/rss/news",
}

def fetch_recent_news(limit_per_feed=3):
    """각 RSS에서 최신 기사 제목과 링크, 요약을 수집"""
    articles = []
    for source_name, url in RSS_FEEDS.items():
        feed = feedparser.parse(url)
        for entry in feed.entries[:limit_per_feed]:
            articles.append({
                "source": source_name,
                "title": entry.get("title", ""),
                "link": entry.get("link", ""),
                "snippet": entry.get("summary", "")[:300]
            })
    return articles

def generate_briefing(articles):
    """Gemini API로 핵심 기사 5개를 선정하고 현업 인사이트 JSON 생성"""
    prompt = f"""
    당신은 자산운용사 및 사무관리회사(기준가 검증, 운용보고서, 운용지원 시스템 담당) 현업 전문가를 보좌하는 AI 비서입니다.
    아래 수집된 기사 목록에서 오늘 가장 중요하고 실무에 도움이 될 만한 기사 **정확히 5개**를 엄선하세요.

    각 기사를 다음 JSON 배열 형식으로 가공해 주세요:
    - id: 1부터 5까지 숫자
    - category: "금융규제", "자산운용", "AI자동화", "테크트렌드" 중 택 1
    - source: 기사 출처명
    - title_ko: 신문 헤드라인처럼 명확한 한국어 제목
    - summary: 핵심 내용 2~3문장 요약
    - insight: 기준가 검증, 보고서 작성, 운용지원 업무 관점에서 이 뉴스가 주는 실무 시사점 1~2문장
    - checkpoints: 현업에서 확인해 볼 만한 체크포인트 2개 (문자열 배열)
    - url: 원문 링크
    - is_lead: 가장 중요한 1개 기사만 true, 나머지는 false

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

# 4. 실행 및 결과 저장
raw_articles = fetch_recent_news()
print(f"총 {len(raw_articles)}개의 원시 기사를 수집했습니다. AI 분석 중...")

briefing_data = {
    "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    "articles": generate_briefing(raw_articles)
}

with open("news.json", "w", encoding="utf-8") as f:
    json.dump(briefing_data, f, ensure_ascii=False, indent=2)

print("완료! news.json 파일이 생성되었습니다.")
print(json.dumps(briefing_data, ensure_ascii=False, indent=2))
