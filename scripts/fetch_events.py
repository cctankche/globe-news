#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
随机地球 · 每日国际新闻 —— GDELT 静态数据生成器

被 GitHub Actions 定时调用（无第三方依赖，纯标准库）：
  1. 读取仓库中已有的 events.json（增量基线）
  2. 抓取最近 N 个 15 分钟 GDELT 事件切片（含 ~20 分钟发布延迟缓冲）
  3. 解析 + 中文映射 + 去重 + 裁剪，合并回 events.json
  4. 只有数据真正变化时才写文件（避免无意义的 commit）

运行：python scripts/fetch_events.py
可选：--slots 8  覆盖多少时间槽（默认 8 = 最近 2 小时，防漏跑）
      --max 8000 保留事件上限
      --out  path 输出路径（默认仓库根 events.json）
"""
import argparse
import csv
import io
import json
import os
import re
import sys
import time
import zipfile
from datetime import datetime, timedelta, timezone
from urllib.request import Request, urlopen

GDELT_BASE = "https://data.gdeltproject.org/gdeltv2/{}.export.CSV.zip"

# ---------------- CAMEO 事件根码 -> 中文 ----------------
ROOT_CN = {
    "01": "公开发表声明", "02": "发出呼吁", "03": "表达合作意向",
    "04": "会晤磋商", "05": "外交合作", "06": "物质合作",
    "07": "提供援助", "08": "作出让步", "09": "调查指控",
    "10": "提出要求", "11": "明确拒绝", "12": "发出威胁",
    "13": "抗议示威", "14": "武力姿态", "15": "降低关系",
    "16": "胁迫施压", "17": "发动袭击", "18": "武装战斗",
    "19": "非常规暴力", "20": "爆发战争",
}

# ---------------- FIPS 国家码 -> 中文 ----------------
FIPS_CN = {
    "AC": "安提瓜和巴布达", "AE": "阿联酋", "AF": "阿富汗", "AG": "阿尔及利亚",
    "AJ": "阿塞拜疆", "AL": "阿尔巴尼亚", "AM": "亚美尼亚", "AO": "安哥拉",
    "AR": "阿根廷", "AS": "澳大利亚", "AU": "奥地利", "BA": "巴林",
    "BC": "博茨瓦纳", "BE": "比利时", "BF": "巴哈马", "BG": "孟加拉国",
    "BH": "伯利兹", "BK": "波斯尼亚和黑塞哥维那", "BL": "玻利维亚", "BM": "缅甸",
    "BN": "贝宁", "BO": "白俄罗斯", "BP": "所罗门群岛", "BR": "巴西",
    "BT": "不丹", "BU": "保加利亚", "BY": "布隆迪", "CA": "加拿大",
    "CB": "柬埔寨", "CD": "乍得", "CE": "斯里兰卡", "CF": "刚果(布)",
    "CG": "刚果(金)", "CH": "中国", "CI": "智利", "CM": "喀麦隆",
    "CO": "哥伦比亚", "CS": "哥斯达黎加", "CT": "中非共和国", "CU": "古巴",
    "CY": "塞浦路斯", "DA": "丹麦", "DJ": "吉布提", "DO": "多米尼加",
    "DR": "多米尼加共和国", "EC": "厄瓜多尔", "EG": "埃及", "EI": "爱尔兰",
    "EK": "赤道几内亚", "EN": "爱沙尼亚", "ER": "厄立特里亚", "ES": "萨尔瓦多",
    "ET": "埃塞俄比亚", "EZ": "捷克", "FI": "芬兰", "FR": "法国",
    "GA": "冈比亚", "GB": "加蓬", "GG": "格鲁吉亚", "GH": "加纳",
    "GM": "德国", "GR": "希腊", "GT": "危地马拉", "GV": "几内亚",
    "GY": "圭亚那", "HA": "海地", "HO": "洪都拉斯", "HR": "克罗地亚",
    "HU": "匈牙利", "IC": "冰岛", "ID": "印度尼西亚", "IE": "以色列",
    "IN": "印度", "IQ": "伊拉克", "IR": "伊朗", "IS": "以色列(巴勒斯坦区)",
    "IT": "意大利", "IV": "科特迪瓦", "JA": "日本", "JM": "牙买加",
    "JO": "约旦", "KE": "肯尼亚", "KG": "吉尔吉斯斯坦", "KN": "朝鲜",
    "KS": "韩国", "KU": "科威特", "KZ": "哈萨克斯坦", "LA": "老挝",
    "LE": "黎巴嫩", "LG": "拉脱维亚", "LH": "立陶宛", "LI": "利比里亚",
    "LL": "以色列(巴勒斯坦区)", "LO": "斯洛伐克", "LT": "莱索托", "LU": "卢森堡",
    "LY": "利比亚", "MA": "马达加斯加", "MG": "蒙古", "MK": "北马其顿",
    "ML": "马里", "MO": "黑山", "MP": "毛里求斯", "MR": "毛里塔尼亚",
    "MU": "阿曼", "MX": "墨西哥", "MY": "马来西亚", "MZ": "莫桑比克",
    "NC": "新喀里多尼亚", "NG": "尼日尔", "NI": "尼日利亚", "NL": "荷兰",
    "NO": "挪威", "NP": "尼泊尔", "NU": "尼加拉瓜", "NZ": "新西兰",
    "PA": "巴拉圭", "PE": "秘鲁", "PH": "菲律宾", "PK": "巴基斯坦",
    "PL": "波兰", "PM": "巴拿马", "PO": "葡萄牙", "PP": "巴布亚新几内亚",
    "PU": "几内亚比绍", "QA": "卡塔尔", "RI": "塞尔维亚", "RM": "罗马尼亚",
    "RO": "罗马尼亚", "RP": "菲律宾", "RS": "俄罗斯", "RW": "卢旺达",
    "SA": "沙特阿拉伯", "SE": "塞舌尔", "SF": "南非", "SG": "塞内加尔",
    "SI": "斯洛文尼亚", "SL": "塞拉利昂", "SM": "圣马力诺", "SN": "新加坡",
    "SO": "索马里", "SP": "西班牙", "SU": "苏丹", "SW": "瑞典",
    "SY": "叙利亚", "SZ": "瑞士", "TH": "泰国", "TI": "土库曼斯坦",
    "TN": "汤加", "TO": "多哥", "TS": "突尼斯", "TU": "土耳其",
    "TW": "中国台湾", "TZ": "坦桑尼亚", "UG": "乌干达", "UK": "英国",
    "UP": "乌克兰", "US": "美国", "UV": "布基纳法索", "UY": "乌拉圭",
    "UZ": "乌兹别克斯坦", "VC": "圣文森特", "VE": "委内瑞拉", "VM": "越南",
    "VN": "越南", "VT": "梵蒂冈", "WA": "纳米比亚", "WE": "西撒哈拉",
    "WI": "西撒哈拉", "WZ": "斯威士兰", "YM": "也门", "ZA": "赞比亚",
    "ZI": "津巴布韦", "GZ": "加沙地带", "WE0": "西撒哈拉",
}


def url_to_title(url):
    """从 URL slug 粗提取标题"""
    path = url.split("/", 3)[-1]
    slug = re.split(r"[?#]", path)[0]
    slug = re.sub(r"\.(html?|php|aspx?)$", "", slug)
    slug = re.sub(r"^\d{2,4}[-/]", "", slug)
    words = re.split(r"[-_/]+", slug)
    words = [w for w in words if len(w) > 1 and not w.isdigit()]
    return " ".join(words)[:120] or url


def fetch_slot(ts, timeout=45):
    """下载并解析一个时间槽的 export CSV；失败返回 None"""
    url = GDELT_BASE.format(ts)
    req = Request(url, headers={"User-Agent": "Mozilla/5.0 random-globe-news"})
    try:
        raw = urlopen(req, timeout=timeout).read()
    except Exception as exc:
        print(f"  [skip] {ts}: download failed ({exc.__class__.__name__})")
        return None
    if not raw:
        return None
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
        text = zf.read(zf.namelist()[0]).decode("utf-8", errors="replace")
    except Exception as exc:
        print(f"  [skip] {ts}: unzip failed ({exc.__class__.__name__})")
        return None
    out = []
    for r in csv.reader(io.StringIO(text), delimiter="\t"):
        if len(r) < 61:
            continue
        try:
            lat, lon = float(r[56]), float(r[57])
        except ValueError:
            continue
        if not (-90 <= lat <= 90 and -180 <= lon <= 180) or not r[60].startswith("http"):
            continue
        root = r[27][:2] if r[27] else ""
        out.append({
            "lat": lat,
            "lon": lon,
            "place": r[52].strip() or "未知地点",
            "country": FIPS_CN.get(r[53], r[53] or "未知"),
            "cc": r[53],
            "action": ROOT_CN.get(root, "其他事件"),
            "tone": float(r[33]) if r[33] else 0,
            "gold": float(r[29]) if r[29] else 0,
            "mentions": int(r[30]) if r[30].isdigit() else 0,
            "time": r[59],
            "url": r[60],
            "domain": r[60].split("/")[2] if "/" in r[60][8:] else "",
            "title": url_to_title(r[60]),
        })
    return out


def main():
    ap = argparse.ArgumentParser()
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap.add_argument("--out", default=os.path.join(root, "events.json"))
    ap.add_argument("--slots", type=int, default=8,
                    help="覆盖的时间槽数量（每槽 15 分钟，默认 8 = 最近 2 小时）")
    ap.add_argument("--max", type=int, default=8000, help="保留事件上限")
    args = ap.parse_args()

    # 读取已有基线
    existing = []
    prev_updated = None
    if os.path.exists(args.out):
        try:
            with open(args.out, encoding="utf-8") as f:
                data = json.load(f)
            existing = data.get("events", [])
            prev_updated = data.get("updated")
        except Exception as exc:
            print(f"[warn] 读取已有 events.json 失败，将全量重建: {exc}")

    # 时间槽：当前 - 20 分钟缓冲，对齐 15 分钟整点
    anchor = datetime.now(timezone.utc) - timedelta(minutes=20)
    anchor = anchor.replace(minute=(anchor.minute // 15) * 15, second=0, microsecond=0)

    new_items = []
    got_slots = 0
    for i in range(args.slots):
        ts = (anchor - timedelta(minutes=15 * i)).strftime("%Y%m%d%H%M") + "00"
        res = fetch_slot(ts)
        if res:
            new_items.extend(res)
            got_slots += 1
        time.sleep(0.3)

    # 合并去重（以 URL 为键，新数据优先）+ 按时间倒序
    seen = set()
    merged = []
    for e in new_items + existing:
        key = e.get("url") or (e.get("place"), e.get("time"))
        if key in seen:
            continue
        seen.add(key)
        merged.append(e)
    merged.sort(key=lambda e: e.get("time", ""), reverse=True)
    merged = merged[:args.max]

    if not merged:
        print("[error] 无任何事件数据，保留原文件不动")
        sys.exit(1)

    updated = datetime.now(timezone.utc).isoformat()
    out = {"count": len(merged), "updated": updated, "events": merged}

    # 无变化则跳过写入（靠 count 与首条 url 粗判，避免频繁空 commit）
    changed = True
    if existing:
        first_old = existing[0].get("url") if existing else None
        first_new = merged[0].get("url") if merged else None
        changed = (len(existing) != len(merged)) or (first_old != first_new)

    if changed:
        tmp = args.out + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, args.out)
        print(f"[ok] 写入 {args.out}: {len(merged)} 条事件，本轮抓取 {got_slots}/{args.slots} 槽，updated={updated}")
    else:
        print(f"[skip] 数据无变化（{len(merged)} 条），未写入")


if __name__ == "__main__":
    main()
