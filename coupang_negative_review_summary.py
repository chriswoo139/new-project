#!/usr/bin/env python3
"""抓取 Coupang 商品差评并自动生成中文总结。

用法示例：
python coupang_negative_review_summary.py \
  --url "https://www.coupang.com/vp/products/123456789" \
  --pages 5 \
  --output summary.md
"""

from __future__ import annotations

import argparse
import random
import re
import time
from collections import Counter
from dataclasses import dataclass
from typing import Iterable
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup


USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)


@dataclass
class Review:
    rating: int
    text: str


def extract_product_id(product_url: str) -> str:
    """从 URL 中提取 productId。"""
    match = re.search(r"/products/(\d+)", product_url)
    if match:
        return match.group(1)

    # 兼容 query 中含 productId 的链接
    parsed = urlparse(product_url)
    query_match = re.search(r"productId=(\d+)", parsed.query)
    if query_match:
        return query_match.group(1)

    raise ValueError("无法从 URL 中提取 productId，请确认链接格式是否为 /vp/products/{id}")


def fetch_review_page(session: requests.Session, product_url: str, product_id: str, page: int, size: int) -> str:
    """请求 Coupang 评论分页 HTML。"""
    review_url = "https://www.coupang.com/vp/product/reviews"
    params = {
        "productId": product_id,
        "page": page,
        "size": size,
        "sortBy": "ORDER_SCORE_ASC",  # 低分优先
        "ratings": "",
        "q": "",
        "viRoleCode": 3,
        "ratingSummary": "true",
    }
    headers = {
        "user-agent": USER_AGENT,
        "referer": product_url,
        "accept-language": "zh-CN,zh;q=0.9,en;q=0.8,ko;q=0.7",
        "x-requested-with": "XMLHttpRequest",
    }
    resp = session.get(review_url, params=params, headers=headers, timeout=20)
    resp.raise_for_status()
    return resp.text


def parse_reviews(html: str) -> list[Review]:
    """从评论 HTML 中解析评分与评论文本。"""
    soup = BeautifulSoup(html, "html.parser")
    items = soup.select("article, li.js_reviewArticleReviewList")
    reviews: list[Review] = []

    for item in items:
        text_el = (
            item.select_one("div.sdp-review__article__list__review__content")
            or item.select_one(".js_reviewArticleContent")
            or item.select_one("p")
        )
        if not text_el:
            continue
        text = " ".join(text_el.get_text(" ", strip=True).split())
        if not text:
            continue

        rating = None
        rating_el = item.select_one("span.js_reviewArticleRatingValue")
        if rating_el:
            m = re.search(r"\d+", rating_el.get_text(" ", strip=True))
            if m:
                rating = int(m.group())

        if rating is None:
            # 兜底：从元素文本中搜索“x점”或“x/5”
            text_blob = item.get_text(" ", strip=True)
            m = re.search(r"([1-5])\s*(?:점|/\s*5)", text_blob)
            if m:
                rating = int(m.group(1))

        if rating is None:
            continue

        reviews.append(Review(rating=rating, text=text))

    return reviews


def is_negative(review: Review, threshold: int = 2) -> bool:
    return review.rating <= threshold


def tokenize(text: str) -> Iterable[str]:
    # 中日韩 + 英文 + 数字的简易 token 规则
    for token in re.findall(r"[\u4e00-\u9fff\uac00-\ud7a3a-zA-Z0-9]{2,}", text.lower()):
        if token not in {"真的", "这个", "那个", "因为", "但是", "还是"}:
            yield token


def summarize(reviews: list[Review], topk_keywords: int = 12, topk_examples: int = 5) -> str:
    if not reviews:
        return "未抓取到差评内容。"

    keyword_counter: Counter[str] = Counter()
    for r in reviews:
        keyword_counter.update(tokenize(r.text))

    keywords = [k for k, _ in keyword_counter.most_common(topk_keywords)]

    # 按长度和关键词命中选代表评论
    scored = []
    keyword_set = set(keywords)
    for r in reviews:
        hit = sum(1 for t in tokenize(r.text) if t in keyword_set)
        score = hit * 2 + min(len(r.text), 200) / 200
        scored.append((score, r))

    top_examples = [r for _, r in sorted(scored, key=lambda x: x[0], reverse=True)[:topk_examples]]

    lines = []
    lines.append("# Coupang 差评总结")
    lines.append("")
    lines.append(f"- 抓取到差评数：**{len(reviews)}**")
    lines.append(f"- 高频问题词：{', '.join(keywords) if keywords else '（无）'}")
    lines.append("")
    lines.append("## 主要问题概览")

    if keywords:
        lines.append(
            "综合低分评论，用户负面反馈主要集中在："
            + "、".join(keywords[:6])
            + " 等方面。"
        )
    else:
        lines.append("评论文本较短或重复，暂未提取出稳定高频问题词。")

    lines.append("")
    lines.append("## 代表性差评")
    for i, r in enumerate(top_examples, start=1):
        lines.append(f"{i}. （{r.rating}星）{r.text}")

    return "\n".join(lines)


def collect_negative_reviews(product_url: str, pages: int, size: int, delay: float) -> list[Review]:
    session = requests.Session()
    session.headers.update({"user-agent": USER_AGENT})

    product_id = extract_product_id(product_url)
    all_reviews: list[Review] = []

    for page in range(1, pages + 1):
        html = fetch_review_page(session, product_url, product_id, page, size)
        reviews = parse_reviews(html)
        negative = [r for r in reviews if is_negative(r)]
        all_reviews.extend(negative)

        # 轻微随机延迟，降低触发风控概率
        time.sleep(delay + random.uniform(0.2, 0.8))

    # 去重
    seen = set()
    deduped = []
    for r in all_reviews:
        key = (r.rating, r.text)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(r)

    return deduped


def main() -> None:
    parser = argparse.ArgumentParser(description="抓取 Coupang 商品差评并生成总结")
    parser.add_argument("--url", required=True, help="商品链接，例如 https://www.coupang.com/vp/products/123456789")
    parser.add_argument("--pages", type=int, default=3, help="抓取页数（默认 3）")
    parser.add_argument("--size", type=int, default=10, help="每页评论条数（默认 10）")
    parser.add_argument("--delay", type=float, default=1.2, help="分页请求基础延时秒数（默认 1.2）")
    parser.add_argument("--output", default="coupang_negative_summary.md", help="输出 markdown 文件名")
    args = parser.parse_args()

    reviews = collect_negative_reviews(args.url, args.pages, args.size, args.delay)
    report = summarize(reviews)

    with open(args.output, "w", encoding="utf-8") as f:
        f.write(report)

    print(f"完成：共抓取差评 {len(reviews)} 条，摘要已写入 {args.output}")


if __name__ == "__main__":
    main()
