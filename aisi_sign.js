/**
 * 爱思助手全能版 · CK 自动抓取 + 每日签到 (Loon / Node.js)
 * ------------------------------------------------------------------
 * 逻辑：
 *   1. 只有 usercenter2.i4.cn 的请求（签到页/积分/签到）才会刷新 token
 *   2. checkclient / getAppList 属于其他域名，仅诊断提示，不刷新签到 token
 *   3. 只有 saveMemberSign 请求里的 body 才是签到参数，不会被普通请求覆盖
 *   4. 抓取失败 / body 缺失 / 签到失败：明确通知，不反复重试
 *
 * Loon 配置（必须复制到 Loon 配置里，JS 本身不会自动注册规则）：
 * ------------------------------------------------------------------
 * [Script]
 * http-request ^https?:\/\/usercenter2\.i4\.cn\/(saveMemberSign|getSignInPageInfo|getuserscore)\.xhtml script-path=aisi_sign.js, requires-body=true, timeout=20, tag=爱思CK抓取1
 * http-request ^https?:\/\/(pub-conf-m|list-app-m)\.i4\.cn\/(checkclient|getAppList)\.xhtml script-path=aisi_sign.js, requires-body=true, timeout=20, tag=爱思CK抓取2
 *
 * [MITM]
 * hostname = usercenter2.i4.cn, usercenter.i4.cn, pub-conf-m.i4.cn, list-app-m.i4.cn
 * ------------------------------------------------------------------
 * 上面的 script-path 也可换成远程 HTTPS URL。签到时间由 Loon 配置里的
 * cron 规则决定（见 loon_aisi_sign.conf），本脚本不再做时间判断。
 * 本地测试：node aisi_sign.js
 * 上传版已清空内嵌 CK；需在 App 内点一次「签到」才会抓取 CK。
 * 仍不要在本脚本里写死任何 token/body 凭证。
 */
'use strict';

const SIGN_URL = 'https://usercenter2.i4.cn/saveMemberSign.xhtml';
const INFO_URL = 'https://usercenter2.i4.cn/getSignInPageInfo.xhtml';
const STORE_KEY = 'aisi_sign_session_v2';
const COOLDOWN_MS = 0; // 已关闭冷却：失效后立即允许重试
const SIGN_CAPTURE_RE = /saveMemberSign\.xhtml/i;
// 只有 usercenter2 的 token 才适用于签到接口；checkclient/getAppList 属于其他域名，不能复用
const TOKEN_CAPTURE_RE = /^https?:\/\/usercenter2\.i4\.cn\/(saveMemberSign|getSignInPageInfo|getuserscore)\.xhtml/i;
const DIAG_CAPTURE_RE = /checkclient\.xhtml|getAppList\.xhtml/i;
const EMBEDDED_SESSION = {
  url: SIGN_URL,
  body: '',
  token: '',
  capturedAt: '',
  status: 'ok'
};

const IS_LOON = typeof $loon !== 'undefined' || typeof $persistentStore !== 'undefined';
const IS_NODE = typeof module !== 'undefined' && !!module.exports && typeof process !== 'undefined';
let fs = null, path = null;
if (IS_NODE) { fs = require('fs'); path = require('path'); }
function fileFor(key) {
  return path.join(__dirname, 'aisi_sign.session.json');
}
function now() { return Date.now(); }

function log(...args) { console.log('[爱思签到]', ...args); }

function notify(title, subtitle, detail) {
  log(title, subtitle, detail);
  if (IS_LOON && typeof $notification !== 'undefined') {
    try { $notification.post(title, subtitle, detail); } catch (e) { log('通知发送失败', e); }
  }
}

// 非签到接口探测：只在「每 6 小时首次」汇报一次 CK 状态，避免刷屏。
// 关键动作（CK 抓取成功/失败、签到结果）不受此节流限制。
const DIAG_KEY = 'aisi_sign_diag_v3';
const DIAG_INTERVAL_MS = 6 * 60 * 60 * 1000;
function notifyDiag(endpoint, action) {
  let state = {};
  try { state = JSON.parse(storeRead(DIAG_KEY) || '{}') || {}; } catch (e) { state = {}; }
  const last = state.last || 0;
  if (now() - last < DIAG_INTERVAL_MS) {
    log('诊断通知节流中，跳过:', endpoint, '剩余分钟:', Math.ceil((DIAG_INTERVAL_MS - (now() - last)) / 60000));
    return;
  }
  state.last = now();
  storeWrite(DIAG_KEY, JSON.stringify(state));
  const s = loadStoredState();
  const bodyDesc = (s && s.body)
    ? '签到 body 已就绪（来源 saveMemberSign）'
    : '签到 body 缺失，请在 App 内点一次签到';
  const tokenDesc = (s && s.token)
    ? '当前 token 来源 ' + (s.tokenFrom || s.capturedFrom || '未知') +
      '，时间 ' + (s.tokenUpdatedAt || s.capturedAt || '未知')
    : 'token 缺失';
  notify('爱思助手签到', '脚本运行中（每6小时汇报）',
    '最近检测到 ' + endpoint + ' 请求。' + bodyDesc + '；' + tokenDesc + '。' +
    (action || '') + ' 本汇报每6小时一次，抓取/签到结果即时通知。');
}

function storeRead(key) {
  if (IS_LOON && typeof $persistentStore !== 'undefined') {
    try { return $persistentStore.read(key); } catch (e) { log('读取存储失败', key, e); }
    return null;
  }
  if (IS_NODE) {
    try { return fs.readFileSync(fileFor(key), 'utf8'); } catch (e) { return null; }
  }
  return null;
}

function storeWrite(key, value) {
  if (IS_LOON && typeof $persistentStore !== 'undefined') {
    return !!$persistentStore.write(value, key);
  }
  if (IS_NODE) {
    try { fs.writeFileSync(fileFor(key), value, 'utf8'); return true; }
    catch (e) { log('写入存储失败', e); return false; }
  }
  return false;
}

function loadStoredState() {
  const raw = storeRead(STORE_KEY);
  if (!raw) return null;
  try {
    const s = JSON.parse(raw);
    return (s && s.body && s.token) ? s : null;
  } catch (e) { log('CK 解析失败', e); return null; }
}

function loadState() {
  const s = loadStoredState();
  if (s) {
    log('使用已保存 CK，body 抓取时间:', s.capturedAt || '未知',
      'token 来源:', s.tokenFrom || s.capturedFrom || '未知',
      'token 更新时间:', s.tokenUpdatedAt || '未知', '状态:', s.status || 'unknown');
    return s;
  }
  log('使用 HAR 内置 CK，抓取时间:', EMBEDDED_SESSION.capturedAt);
  return JSON.parse(JSON.stringify(EMBEDDED_SESSION));
}

function saveState(s) { return storeWrite(STORE_KEY, JSON.stringify(s)); }

function ckEmpty(s) { return !s || !s.body || !s.token; }
function ckCooling(s) { return false; } // 冷却已关闭，始终允许重试
function markInvalid(s, reason) {
  s.status = 'invalid';
  s.lastError = reason;
  saveState(s);
  log('CK 标记为失效（无冷却，可立即重试）:', reason);
}
function markOk(s) {
  s.status = 'ok';
  delete s.invalidUntil;
  delete s.lastError;
  saveState(s);
}

function parseResponse(data) {
  if (!data) return null;
  const text = String(data).trim();
  try { return JSON.parse(text); } catch (e) {}
  if (typeof Buffer !== 'undefined') {
    try { return JSON.parse(Buffer.from(text, 'base64').toString('utf8')); } catch (e) {}
  }
  if (typeof atob === 'function') {
    try { return JSON.parse(atob(text)); } catch (e) {}
  }
  return null;
}

function httpPost(session, callback) {
  const headers = {
    'Host': 'usercenter2.i4.cn',
    'Content-Type': 'application/x-www-form-urlencoded',
    'Accept': '*/*',
    'Accept-Language': 'zh-CN,zh-Hans;q=0.9',
    'User-Agent': '%E5%85%A8%E8%83%BD%E7%89%88/3 CFNetwork/3896.100.1.2.1 Darwin/27.0.0',
    'X-Asi-Internal': '1',
    'token': session.token
  };
  const url = session.url || SIGN_URL;
  if (IS_LOON) {
    $httpClient.post({ url: url, headers: headers, body: session.body },
      (err, resp, data) => callback(err, resp, data));
    return;
  }
  if (IS_NODE) {
    const https = require('https');
    const u = new URL(url);
    const buf = Buffer.from(session.body, 'utf8');
    const req = https.request({
      hostname: u.hostname, path: u.pathname + u.search, method: 'POST',
      headers: Object.assign({}, headers, { 'Content-Length': buf.length })
    }, res => {
      const chunks = [];
      res.on('data', c => chunks.push(c));
      res.on('end', () => callback(null, { statusCode: res.statusCode, headers: res.headers },
        Buffer.concat(chunks).toString('utf8')));
    });
    req.on('error', e => callback(e, null, null));
    req.write(buf);
    req.end();
    return;
  }
  callback(new Error('当前环境不支持发起请求'), null, null);
}

function finish() {
  if (!IS_LOON || typeof $done === 'undefined') return;
  // Loon 中 $done() 会断开请求；$done({}) 才表示放行原始请求
  if (typeof $request !== 'undefined' && $request) $done({});
  else $done();
}

// 签到：先查状态，再决定签到；空 CK 直接跳过（已无冷却）
function doSign() {
  const s = loadState();
  if (ckEmpty(s)) {
    notify('爱思助手签到', '签到跳过', 'CK 为空，已跳过签到；请在爱思助手 App 内点一次签到以抓取 CK');
    finish();
    return;
  }
  log('开始签到，body 抓取时间:', s.capturedAt || '未知',
    'token 来源:', s.tokenFrom || s.capturedFrom || '未知',
    'token 更新时间:', s.tokenUpdatedAt || '未知');

  let todaySigned = null;
  let currentScore = null;
  httpPost({ url: INFO_URL, body: s.body, token: s.token }, (err1, resp1, data1) => {
    if (err1) {
      log('签到状态查询失败，继续尝试签到:', err1);
    } else {
      const info = parseResponse(data1);
      if (!info || info.code !== 0) {
        log('签到状态查询异常，继续尝试签到:', String(data1).slice(0, 200));
      } else {
        const infoData = info.data || {};
        currentScore = (infoData.scoredata || {}).score || null;
        const list = infoData.signin || [];
        for (let i = 0; i < list.length; i++) {
          if (list[i].today) { todaySigned = true; break; }
        }
        if (todaySigned === null) todaySigned = false;
        log('状态查询: code=', info.code, '总积分=', currentScore, '今日已签到=', todaySigned);
      }
    }

    if (todaySigned === true) {
      markOk(s);
      notify('爱思助手签到', '今日已签到',
        '今日已签到，无新增积分；当前总积分 ' + (currentScore === null ? '未知' : currentScore));
      finish();
      return;
    }

    httpPost(s, (err, resp, data) => {
      if (err) {
        notify('爱思助手签到', '签到失败', '网络请求异常：' + String(err));
        finish();
        return;
      }
      log('HTTP', resp && resp.statusCode, '响应:', String(data).slice(0, 500));
      const res = parseResponse(data);
      if (!res) {
        notify('爱思助手签到', '签到失败', '接口响应解析失败：' + String(data).slice(0, 120));
        finish();
        return;
      }
      const d = res.data || {};
      if (res.code === 0) {
        markOk(s);
        notify('爱思助手签到', '签到成功',
          '本次获得积分 ' + (d.score || 0) + '；当前总积分 ' + (d.totalscore || 0));
      } else if (res.code === 2) {
        markInvalid(s, '接口返回 code=2，且状态查询显示今日未签到');
        notify('爱思助手签到', '签到失败',
          'CK 已过期或无效（code=2，状态查询显示今日未签到；CK 来源: ' +
          (s.capturedFrom || '未知') + '）；请在 App 内点一次签到后重新抓包');
      } else if (res.code === 1) {
        const msg = String(res.message || '');
        markInvalid(s, 'code=1：' + msg);
        if (/登录超时|重新登录|token|登录/i.test(msg)) {
          notify('爱思助手签到', '签到失败',
            'CK 已过期（' + msg + '）；下次打开爱思助手会自动刷新 token，若仍失败请在 App 内点一次签到');
        } else {
          notify('爱思助手签到', '签到失败',
            '参数异常：' + (msg || 'body 已损坏，请重新抓包'));
        }
      } else {
        notify('爱思助手签到', '签到失败',
          '接口返回 code=' + res.code + '，原因：' + (res.message || '未知'));
      }
      finish();
    });
  });
}

// 任意 i4.cn 请求刷新 token；只有 saveMemberSign 的 body 会覆盖签到 body
function captureSession() {
  const headers = $request.headers || {};
  const internal = Object.keys(headers).some(k => k.toLowerCase() === 'x-asi-internal');
  if (internal) { log('内部请求，跳过抓取'); finish(); return; }
  const url = $request.url || '';
  const endpoint = url.split('/').pop() || 'i4.cn 接口';
  if (!TOKEN_CAPTURE_RE.test(url)) {
    if (DIAG_CAPTURE_RE.test(url)) {
      notifyDiag(endpoint, '该接口属于其他域名，token 不用于签到；请在 App 内进入签到页/点签到刷新凭据。');
    }
    finish();
    return;
  }

  let token = '';
  Object.keys(headers).forEach(k => { if (k.toLowerCase() === 'token') token = headers[k]; });
  const body = typeof $request.body === 'string' ? $request.body : JSON.stringify($request.body || {});
  const isSign = SIGN_CAPTURE_RE.test(url);

  if (!token) {
    notifyDiag(endpoint, '本次请求未带 token，未刷新。');
    finish();
    return;
  }

  const current = loadStoredState() || JSON.parse(JSON.stringify(EMBEDDED_SESSION));
  const hasBody = !!(current.body && current.body.indexOf('json=') === 0);
  const wasInvalid = current.status === 'invalid';

  if (!isSign) {
    // token 每次请求都是新密文，但内容同一份会话凭据，直接刷新即可
    current.token = token;
    current.tokenFrom = url;
    current.tokenUpdatedAt = new Date().toISOString();
    current.status = 'ok';
    delete current.lastError;
    if (!saveState(current)) {
      notify('爱思助手签到', 'CK 抓取失败', '已抓到新 token 但保存失败，请检查 Loon 持久化存储权限');
      finish();
      return;
    }
    log('token 已刷新:', endpoint, 'tokenLen=', token.length, 'body 保留=', hasBody);
    if (wasInvalid) {
      notify('爱思助手签到', 'CK token 已刷新',
        '检测到 ' + endpoint + '，已更新 token；下次签到将使用新凭证' +
        (hasBody ? '' : '，但签到 body 仍缺失，请在 App 内点一次签到'));
    } else {
      notifyDiag(endpoint, 'token 已刷新，签到 body 未改动。' + (hasBody ? '' : '请在 App 内点一次签到补齐 body。'));
    }
    finish();
    return;
  }

  if (!body || body.indexOf('json=') !== 0) {
    notify('爱思助手签到', 'CK 抓取失败',
      '签到请求缺少有效 body（来源: saveMemberSign），已跳过签到');
    finish();
    return;
  }

  current.body = body;
  current.token = token;
  current.capturedAt = new Date().toISOString();
  current.tokenUpdatedAt = current.capturedAt;
  current.capturedFrom = url;
  current.tokenFrom = url;
  current.status = 'ok';
  delete current.lastError;
  if (!saveState(current)) {
    notify('爱思助手签到', 'CK 抓取失败',
      '已抓到签到 CK 但保存失败，已跳过签到；请检查 Loon 持久化存储权限');
    finish();
    return;
  }
  notify('爱思助手签到', 'CK 已抓取',
    '已获取最新签到 body 与 token（来源: saveMemberSign），正在自动签到');
  doSign();
}

if (typeof $request !== 'undefined' && $request) {
  captureSession();
} else {
  doSign();
}
