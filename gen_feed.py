#!/usr/bin/env python3
# 生成 商业周刊中文版 的 RSS 源（数据来自网易号，无需登录）
# 输出: out/bbwc.xml  —— 给 KOReader News downloader 订阅
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone, timedelta
from email.utils import format_datetime
from html import unescape

MEDIA_PAGE = "https://www.163.com/dy/media/T1443075514906.html"
# 列表页只认手机 UA；正文页反过来只认桌面 UA（两个都试过，别调换）
UA_MOBILE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) "
             "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1")
UA_DESKTOP = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
LIMIT = int(os.environ.get("LIMIT", "20"))
OUT = os.environ.get("OUT", os.path.join(os.path.dirname(os.path.abspath(__file__)), "out", "bbwc.xml"))
CN = timezone(timedelta(hours=8))


def get(url, ua=UA_DESKTOP, tries=3):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": ua})
            return urllib.request.urlopen(req, timeout=25).read().decode("utf-8", "ignore")
        except Exception as e:  # noqa
            last = e
            time.sleep(2 * (i + 1))
    raise last if last else RuntimeError("fetch failed: " + url)


def list_items():
    s = get(MEDIA_PAGE, UA_MOBILE)
    i = s.find("doc_list_data")
    j = s.find("[", i)
    lst, _ = json.JSONDecoder().raw_decode(s[j:])
    return lst


def article_body(docid):
    """返回 (html正文, 是否被网易截断)"""
    h = get("https://www.163.com/dy/article/%s.html" % docid)
    i = h.find('class="post_body"')
    if i < 0:
        return "", False
    end = h.find("</div>", i)
    body = h[i:end]
    body = body.split(">", 1)[1]
    truncated = "继续阅读" in body
    if truncated:
        # 去掉“继续阅读/全文共计N字”尾巴
        body = re.sub(r"<p[^>]*>\s*(<strong>)?继续阅读.*$", "", body, flags=re.S)
    return body.strip(), truncated


def esc(t):
    return (t or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def cdata(t):
    return "<![CDATA[" + (t or "").replace("]]>", "]]]]><![CDATA[>") + "]]>"


def main():
    items = list_items()[:LIMIT]
    parts = []
    for it in items:
        docid = it.get("docid")
        title = it.get("title") or ""
        link = "https://www.163.com/dy/article/%s.html" % docid
        try:
            body, truncated = article_body(docid)
        except Exception as e:
            body, truncated = "", False
            print("warn: %s %s" % (docid, e), file=sys.stderr)
        if len(body) < 50:
            body = "<p>%s</p>" % esc(it.get("digest") or "")
        if truncated:
            body += ('<p><i>（网易号网页版只放出一部分，全文请在手机上打开：'
                     '<a href="%s">%s</a>）</i></p>' % (link, link))
        cover = it.get("imgsrc") or ""
        if cover and "<img" not in body[:400]:
            body = '<p><img src="%s"/></p>' % esc(cover) + body
        pub = it.get("ptime") or ""
        try:
            dt = datetime.strptime(pub, "%Y-%m-%d %H:%M:%S").replace(tzinfo=CN)
        except Exception:
            dt = datetime.now(CN)
        parts.append(
            "  <item>\n"
            "    <title>%s</title>\n"
            "    <link>%s</link>\n"
            "    <guid isPermaLink=\"true\">%s</guid>\n"
            "    <pubDate>%s</pubDate>\n"
            "    <description>%s</description>\n"
            "    <content:encoded>%s</content:encoded>\n"
            "  </item>\n" % (
                esc(title), esc(link), esc(link),
                format_datetime(dt), cdata(body), cdata(body))
        )
        time.sleep(0.2)

    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">\n'
        '<channel>\n'
        '  <title>商业周刊中文版</title>\n'
        '  <link>https://www.163.com/dy/media/T1443075514906.html</link>\n'
        '  <description>彭博商业周刊/中文版（网易号同步）</description>\n'
        '  <language>zh-cn</language>\n'
        '  <lastBuildDate>%s</lastBuildDate>\n'
        % format_datetime(datetime.now(CN))
        + "".join(parts)
        + '</channel>\n</rss>\n'
    )
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(xml)
    print("wrote %s (%d items, %d bytes)" % (OUT, len(parts), len(xml)))


if __name__ == "__main__":
    main()
