import os
import json
import time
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

# 1. 수집할 RSS 피드 목록 (AI·자본시장 비중 확대, 법규는 참고용 축소)
RSS_FEEDS = {
    # [AI 트렌드 & 실무 자동화]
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

    # [자본시장 & 자산운용 동향]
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

    # [금융법규 참고용 - 소수만 수집]
    "금융법규 참고": {
        "url": google_news_rss(
            "(site:fsc.go.kr OR site:fss.or.kr OR site:kofia.or.kr OR 금융위원회 OR 금융감독원) "
            "(금융투자업규정 OR 시행세칙 OR 업무보고서 OR 공시서식 OR IFRS)"
        ),
        "limit": 5
    },
}

def fetch_recent_news():
    """각 RSS에서 최신 기사 제목과 링크, 요약을 수집"""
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
                "link": link,
                "snippet": entry.get("summary", "")[:250]
            })
    return articles

def generate_briefing(articles):
    """AI 트렌드 + 자본시장 중심 30개 브리핑 생성 (법규는 하단 참고용)"""
    prompt = f"""
    당신은 펀드 사무관리회사 현업 전문가(기준가 검증·보고서·운용지원 담당)가 최신 AI 트렌드와 자본시장 동향을 빠르게 따라갈 수 있도록 돕는 AI 비서입니다.
    아래 수집된 기사 목록에서 중복과 노이즈를 제외하고 **최대 30개(최소 25개 이상)**의 기사를 엄선해 주세요.

    [배치 순서 및 비율 - 반드시 준수]
    1. 앞쪽(id 
