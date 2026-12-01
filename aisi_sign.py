#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""爱思助手全能版 · CK 自动抓取 + 每日签到（Windows / Python 3）

用法：
  python aisi_sign.py                          # 签到（CK 为空/失效会跳过）
  python aisi_sign.py --import-har X.har       # 从 Loon HAR 抓取 CK 并保存
  python aisi_sign.py --show                   # 查看当前 CK 状态
  python aisi_sign.py --reset                  # 清除 CK 失效标记，立即重试
  python aisi_sign.py --force                  # 忽略失效冷却期强制签到
日志：同目录 aisi_sign.log
CK 状态：同目录 aisi_sign.session.json（含 status / invalidUntil）
上传版已清空内嵌 CK；需在 App 内点一次「签到」才会抓取 CK。
注意：不要把 token/body 凭证写进本文件。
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
COOLDOWN_SECONDS = 6 * 60 * 60

EMBEDDED_SESSION = {
    "url": SIGN_URL,
    "body": "",
    "token": "",
    "capturedAt": "",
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
    until = s.get("invalidUntil") or 0
    return s.get("status") == "invalid" and until > time.time()


def mark_invalid(s, reason):
    s["status"] = "invalid"
    s["invalidUntil"] = time.time() + COOLDOWN_SECONDS
    s["lastError"] = reason
    save_state(s)
    log("CK 标记为失效，冷却 6 小时: %s" % reason)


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
    if ck_cooling(s) and not force:
        left = int((s["invalidUntil"] - time.time()) / 60) + 1
        log("签到跳过：CK 已失效，冷却中（约 %d 分钟）；请重新打开 App 抓取 CK，或用 --force 强制重试" % left)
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
        mark_invalid(s, "参数异常：%s" % (res.get("message") or ""))
        log("签到失败：参数异常：%s" % (res.get("message") or "body 已损坏，请重新抓包"))
        return False
    log("签到失败：接口返回 code=%s，原因：%s" % (code, res.get("message") or "未知"))
    return False


def main():
    parser = argparse.ArgumentParser(description="爱思助手 CK 抓取 + 每日签到")
    parser.add_argument("--import-har", metavar="PATH", help="从 HAR 抓取 CK 并保存")
    parser.add_argument("--show", action="store_true", help="显示当前 CK 状态")
    parser.add_argument("--reset", action="store_true", help="清除 CK 失效标记")
    parser.add_argument("--force", action="store_true", help="忽略失效冷却期强制签到")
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
        if ck_cooling(s):
            log("冷却剩余: %d 分钟" % (int((s["invalidUntil"] - time.time()) / 60) + 1))
        if s.get("lastError"):
            log("上次错误: %s" % s["lastError"])
        sys.exit(0)
    sys.exit(0 if sign(force=args.force) else 1)


if __name__ == "__main__":
    main()
