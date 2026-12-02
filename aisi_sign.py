#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""爱思助手全能版 · CK 自动抓取 + 每日签到（Windows / Python 3）

用法：
  python aisi_sign.py                          # 签到（CK 为空/失效会跳过）
  python aisi_sign.py --import-har X.har       # 从 Loon HAR 抓取 CK 并保存
  python aisi_sign.py --show                   # 查看当前 CK 状态
  python aisi_sign.py --reset                  # 清除 CK 失效标记，立即重试
  python aisi_sign.py --force                  # 兼容旧参数（已无冷却，无需使用）
日志：同目录 aisi_sign.log
CK 状态：同目录 aisi_sign.session.json（含 status / lastError，无冷却）
注意：body/token 属于账号凭证，请勿公开本文件。
"""
import argparse
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SIGN_URL = "https://usercenter2.i4.cn/saveMemberSign.xhtml"
INFO_URL = "https://usercenter2.i4.cn/getSignInPageInfo.xhtml"
SESSION_FILE = os.path.join(BASE_DIR, "aisi_sign.session.json")
LOG_FILE = os.path.join(BASE_DIR, "aisi_sign.log")
COOLDOWN_SECONDS = 0  # 已关闭冷却，失效后立即允许重试

EMBEDDED_SESSION = {
    "url": SIGN_URL,
    "body": "json=DEGyvw/PKnPp%2B2VFrpQDXx%2B3ATeUH5HLBj2/EHwkJWvzvFPBINo%2B0UiioAZ7zyiGwaljA44Dt3URdyvMhmdxgBfBUhrYRR5TUKtwnx48QCCsbqRCNbOY/R%2BH8%2BUNpA4UF7pEwBHwQjwoJllS72nMujA9XFJ/eTHewnjgcosHAM16PY4koWzEWJheW83Q7Kop6y9Wm7W52C4nyl0CirEuKkb8pYAfBXhXXwRVLqo1yV9MbQvkp8dbcxaCmCjLCe6ygUEUmkspJKz85W4TvZS7JJq8JWuEJVHynNE%2BMMfO1j38N9IcYUNcd6AFVq1lClNTazbMKuFZTSTwHVOHCW5nj4nM7mgsL5qh6XGqiTBzfTkJQN35Z7WuufBSRUQf%2BSE5GMr1lle%2Bo%2BnFFyn52KpVoUnzbRaShAJEPkPC2M0ujota1oY85YoRaJZ9tikbLbLtdKgNq7pSso/xE4h58JRVtIw22McabMoX7T96jAwnip9NRad%2Bb9N5UzSHH%2Bh5RNKsSpUbguCEUTXYEFxX/zpjxH1nog2lT8HpxzZz1axnIWDVEBo2t%2BFG8EJJwYwfu60usg1aAKp5id5Qh6/lMAEaUkfvxULY96SUmaXEY/aGekKkcFip%2Bn8zvJB5P9s6FYZwtgHeo5Av9WVu7UElexULUdw7nFzV%2BZiIh9RD0nw3Y3scfTm9bfgEIXenUaXFykwNndQL%2B%2BjBWQI%2BNoJJeAndoqUDiD96NaroSZzgW%2ByFTDhpZVKXeD9isn0qB5nw0UENxnkMp5XucLAiIbg4rasqw8cNNMR2IsZqEX3PY5umD8LlP3fKN4NCpLpRERk7lBkCNES2/xtC9wTQjKyDOafgvABZFMJf9MEs/Ik3S9LScMhCY6ozc2b8qpGjrElrY4964ug%2Bry9gfkWYCboYtc/lNW52z%2BE84Q7OQSNyza8uC7xU9XrOv7J65gPQT%2BTvAHz5Rdf8P0d9rBHUcuoi%2BCf3tw3a7aoRq4LWTLq8NtI2%2BbktDKR9ncvIACsnelBjRpPTBNpYAr4NZ03BKRvaJ7zoaCPye1ZEvH3c8juKHK04NJ6d5m2cARimFem7Qjyf25vriWYdcv1kWnZmJlLqNkg50JrW0C8SchsQ7IMPOQig3C9bYq69w53QtKS0Mf5aBRBwTP7s3a2xFoOQVSWTDP8hePsQy688//7atmdYX%2BCUSsc=",
    "token": "UvqnHManBrd8F4ecIVYS9E7SLvq7OWSBEdg9BxyxkBqOGuRLLOIKixNbukaGYEXY1/dcNrQcnbIgC%2Bf3Vo9zPVNkUYw4OsQODYJk/N7dL14lql1UXkigs4ZoKgOBxvPfUSSFXUWa6mC/8dGR4PoVPxQ6DSejvgQqzqQgWRyvxFVcfvjXWB4IhYubbrZemb9MiH6PFZ3ugSFeuJCySl08tnvRWOlW1CSVfKKc4LL9v7Xt3MvSAgTJCN%2Bj%2Bf90FpRoFTrQEdv/4tfzdA%2B7NA6WamCcOVJ3XMy%2BBialtxakxdki4abTWY/aY/ZiR%2B1jyjCVnjO8OGFBGMHPFRhfLNzQBm3DokehIrurXdWY79ObZDPIvn4ffdmbfbzavCowKsiTTkWKrYiLN0Et86C7vZwvieAkzk0j0cMcM3aWgdwmpkHvksBHzW2iXWn0khqRExuIwxcRFarz7Nkk0/dgbJCdNv1L0eTLOokoDv9Bk87iIIC7JzmyKwYewUzY0TTY1GnoGwk2h5yWAHDJNcN7LXiEi5exmjQbWPt2CEHyQ8U2E9ganQb2FThRHl5P/cUE4WFPiyQqDZPrBK1OleXaI02/F48Ev6lAxU1MDyYKvO%2BO2IqZp37YMNbMEwuSFRFRWbgZOfuJYTOxwZ24pPzEKsw7rikO%2BHptl1cUCYXaD0McYKUnIie8oF37nEvzY1agHw9ojf1jXHioRPq1DVkYB6gcdT9Ku7SVgIvzW2iAKLLCo7TucB5vY36VM%2Bz5laQWyDR2y4vkQqAmaNEsbBhA9EgzvPs33U09tJLP94eyKyVhn0zNQRzL5o9w3W9jFr1BU5bYqyfjRPJDIx1/6lJYoBJokSTnFcKE8/d6qIX%2Buc/y3zttrjjqWzX6idWnWulNJdoNQV4EtZmSAIqLewQACjCEne4thuy7%2B1GdOFpLbY/6327oeE7oGgUDsxZgQlQrh8cLPznBAWJPTGS5OjsBEsnGiHdn5GDx8qZzKWwk0m616Ld72g7xNrygOtFzzs4/0Ilv",
    "capturedAt": "2026-11-21T12:23:11.215+08:00",
    "status": "ok",
}


def log(msg):
    line = "[%s] %s" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg)
    print(line)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def load_state():
    if os.path.exists(SESSION_FILE):
        try:
            with open(SESSION_FILE, encoding="utf-8") as f:
                s = json.load(f)
            if s.get("body") and s.get("token"):
                log("使用已保存 CK，抓取时间: %s，状态: %s，来源: %s" %
                    (s.get("capturedAt", "未知"), s.get("status", "unknown"),
                     s.get("capturedFrom", "未知")))
                return s
        except Exception as e:
            log("CK 文件读取失败，改用内置 CK: %s" % e)
    log("使用 HAR 内置 CK，抓取时间: %s" % EMBEDDED_SESSION.get("capturedAt"))
    return dict(EMBEDDED_SESSION)


def save_state(s):
    with open(SESSION_FILE, "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False, indent=2)
    log("CK 已保存到 %s" % SESSION_FILE)


def ck_empty(s):
    return not s or not s.get("body") or not s.get("token")


def ck_cooling(s):
    return False  # 冷却已关闭，始终允许重试


def mark_invalid(s, reason):
    s["status"] = "invalid"
    s["lastError"] = reason
    save_state(s)
    log("CK 标记为失效（无冷却，可立即重试）: %s" % reason)


def mark_ok(s):
    s["status"] = "ok"
    s.pop("invalidUntil", None)
    s.pop("lastError", None)
    save_state(s)


def decode_post_text(entry):
    pd = entry["request"].get("postData", {})
    text = pd.get("text", "")
    if text.startswith("json="):
        return text
    try:
        decoded = base64.b64decode(text).decode("utf-8")
        if decoded.startswith("json="):
            return decoded
    except Exception:
        pass
    return text


def import_har(path):
    with open(path, encoding="utf-8") as f:
        har = json.load(f)
    candidates = []
    for entry in har.get("log", {}).get("entries", []):
        url = entry["request"]["url"]
        if "i4.cn" not in url:
            continue
        body = decode_post_text(entry)
        if not body.startswith("json="):
            continue
        token = ""
        for h in entry["request"].get("headers", []):
            if h["name"].lower() == "token":
                token = h["value"]
                break
        if not token:
            continue
        candidates.append((url, body, token,
                           entry.get("startedDateTime") or datetime.now().isoformat()))
    if not candidates:
        log("CK 抓取失败：HAR 中未找到带 token 且 body 为 json= 的 i4.cn 请求；请在 App 内点一次签到后重新抓包")
        return False
    sign_candidates = [c for c in candidates if "saveMemberSign.xhtml" in c[0]]
    if sign_candidates:
        url, body, token, ts = sign_candidates[0]
    else:
        url, body, token, ts = candidates[0]
        log("警告：HAR 中未找到 saveMemberSign 签到请求，以下 CK 来自 %s，可能签到失败；请在 App 内点一次签到后重新抓包" % url)
    save_state({
        "url": SIGN_URL,
        "body": body,
        "token": token,
        "capturedAt": ts,
        "capturedFrom": url,
        "status": "ok",
    })
    log("CK 抓取成功（来源: %s），可直接签到" % url)
    return True


def parse_response(data):
    text = (data or "").strip()
    try:
        return json.loads(text)
    except Exception:
        pass
    try:
        return json.loads(base64.b64decode(text).decode("utf-8"))
    except Exception:
        return None


def post(session, url):
    headers = {
        "Host": "usercenter2.i4.cn",
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "*/*",
        "Accept-Language": "zh-CN,zh-Hans;q=0.9",
        "User-Agent": "%E5%85%A8%E8%83%BD%E7%89%88/3 CFNetwork/3896.100.1.2.1 Darwin/27.0.0",
        "X-Asi-Internal": "1",
        "token": session["token"],
    }
    req = urllib.request.Request(url, data=session["body"].encode("utf-8"),
                                 headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, resp.read().decode("utf-8", "replace"), None
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace"), None
    except Exception as e:
        return None, None, str(e)


def sign(force=False):
    s = load_state()
    if ck_empty(s):
        log("签到跳过：CK 为空；请打开爱思助手 App 或签到页自动抓取 CK")
        return True
    log("开始签到，CK 抓取时间: %s，来源: %s" %
        (s.get("capturedAt", "未知"), s.get("capturedFrom", "未知")))

    today_signed = None
    current_score = None
    status, raw_info, err = post(s, INFO_URL)
    if err:
        log("签到状态查询失败，继续尝试签到: %s" % err)
    else:
        log("状态查询 HTTP %s" % status)
        info = parse_response(raw_info)
        if info and info.get("code") == 0:
            info_data = info.get("data") or {}
            current_score = (info_data.get("scoredata") or {}).get("score")
            for item in info_data.get("signin") or []:
                if item.get("today"):
                    today_signed = True
                    break
            if today_signed is None:
                today_signed = False
        else:
            log("状态查询异常，继续尝试签到: %s" % raw_info[:200])

    if today_signed:
        mark_ok(s)
        log("今日已签到，无新增积分；当前总积分 %s" %
            (current_score if current_score is not None else "未知"))
        return True

    status, raw, err = post(s, SIGN_URL)
    if err:
        log("签到失败：网络请求异常：%s" % err)
        return False
    log("HTTP %s" % status)
    log("响应: %s" % raw[:500])
    res = parse_response(raw)
    if not res:
        log("签到失败：接口响应解析失败：%s" % (raw or "")[:120])
        return False
    d = res.get("data") or {}
    code = res.get("code")
    if code == 0:
        mark_ok(s)
        log("签到成功：本次获得积分 %s；当前总积分 %s" %
            (d.get("score", 0), d.get("totalscore", 0)))
        return True
    if code == 2:
        mark_invalid(s, "接口返回 code=2，且状态查询显示今日未签到")
        log("签到失败：CK 已过期或无效（code=2，状态查询显示今日未签到；CK 来源: %s）；请在 App 内点一次签到后重新抓包" %
            s.get("capturedFrom", "未知"))
        return False
    if code == 1:
        msg = str(res.get("message") or "")
        mark_invalid(s, "code=1：" + msg)
        if any(k in msg for k in ("登录超时", "重新登录", "token", "登录")):
            log("签到失败：CK 已过期（%s）；请重新抓包或在 App 内点一次签到" % msg)
        else:
            log("签到失败：参数异常：%s" % (msg or "body 已损坏，请重新抓包"))
        return False
    log("签到失败：接口返回 code=%s，原因：%s" % (code, res.get("message") or "未知"))
    return False


def main():
    parser = argparse.ArgumentParser(description="爱思助手 CK 抓取 + 每日签到")
    parser.add_argument("--import-har", metavar="PATH", help="从 HAR 抓取 CK 并保存")
    parser.add_argument("--show", action="store_true", help="显示当前 CK 状态")
    parser.add_argument("--reset", action="store_true", help="清除 CK 失效标记")
    parser.add_argument("--force", action="store_true", help="兼容旧参数（已无冷却）")
    args = parser.parse_args()
    if args.import_har:
        sys.exit(0 if import_har(args.import_har) else 1)
    if args.reset:
        s = load_state()
        mark_ok(s)
        log("已清除 CK 失效标记")
        sys.exit(0)
    if args.show:
        s = load_state()
        log("CK 状态: %s" % ("空" if ck_empty(s) else s.get("status", "unknown")))
        log("抓取时间: %s" % s.get("capturedAt"))
        log("CK 来源: %s" % s.get("capturedFrom", "未知"))
        log("body 长度: %d, token 长度: %d" % (len(s.get("body", "")), len(s.get("token", ""))))
        if s.get("lastError"):
            log("上次错误: %s" % s["lastError"])
        sys.exit(0)
    sys.exit(0 if sign(force=args.force) else 1)


if __name__ == "__main__":
    main()
