"""Zero-CDN inline Chinese Ingress UI for the Qinhua Gas read-only add-on."""
from __future__ import annotations

HTML = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>秦华燃气（只读监控）</title>
<style>
:root{--bg:#f3f6fb;--card:#fff;--ink:#132033;--muted:#5b6b82;--line:#e2e8f2;--accent:#1666d8;--accent-bg:#eaf2ff;--ok:#157f3c;--ok-bg:#eaf8ef;--warn:#b45309;--warn-bg:#fef6e6;--err:#b91c1c;--err-bg:#fef2f2}
*{box-sizing:border-box}
body{margin:0;font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB",sans-serif;background:var(--bg);color:var(--ink)}
.wrap{max-width:960px;margin:0 auto;padding:24px 16px 48px}
.hero{display:flex;flex-wrap:wrap;gap:14px;align-items:center;justify-content:space-between;margin-bottom:18px}
.title{margin:0;font-size:24px;font-weight:700;display:flex;align-items:center;gap:10px}
.badge{font-size:12px;font-weight:600;padding:3px 10px;border-radius:999px;background:var(--accent-bg);color:var(--accent)}
.sub{margin:4px 0 0;color:var(--muted);font-size:13px}
.actions{display:flex;flex-wrap:wrap;gap:8px}
button{cursor:pointer;border:0;border-radius:10px;padding:9px 15px;font:inherit;font-weight:600;background:var(--accent);color:#fff;transition:.15s}
button:hover{filter:brightness(1.06)}
button.sec{background:#e7edf7;color:var(--ink)}
button.warn{background:#d97706;color:#fff}
button.danger{background:#dc2626;color:#fff}
.banner{border-radius:14px;padding:13px 16px;margin-bottom:14px;border:1px solid transparent;font-size:14px;display:none}
.banner.show{display:block}
.banner.warn{background:var(--warn-bg);border-color:#fcd34d;color:#78350f}
.banner.ok{background:var(--ok-bg);border-color:#86efac;color:#14532d}
.banner.err{background:var(--err-bg);border-color:#fca5a5;color:#7f1d1d}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(310px,1fr));gap:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:18px 20px;box-shadow:0 4px 16px rgba(15,35,66,.04);margin-bottom:14px}
.card h2{margin:0 0 12px;font-size:16px;font-weight:700;display:flex;align-items:center;justify-content:space-between;gap:8px}
.pills{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:10px;margin-bottom:12px}
.pill{background:#f8fafd;border:1px solid var(--line);border-radius:12px;padding:10px 12px}
.pill .k{font-size:12px;color:var(--muted)}
.pill .v{font-size:14px;font-weight:700;margin-top:2px;word-break:break-word}
.v.ok{color:var(--ok)}.v.warn{color:var(--warn)}.v.err{color:var(--err)}
.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-top:12px}
.metric{background:#f8fafd;border:1px solid var(--line);border-radius:12px;padding:10px 12px}
.metric .k{font-size:12px;color:var(--muted)}
.metric .v{font-size:15px;font-weight:700;margin-top:2px;word-break:break-word}
.row{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
input,select{width:100%;padding:10px 12px;border:1px solid #cbd5e1;border-radius:10px;font:inherit;background:#fff;color:var(--ink)}
label{display:block;font-size:13px;color:var(--muted);margin:8px 0 6px}
.steps{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;margin:12px 0}
.step{background:#f8fafd;border:1px solid var(--line);border-radius:12px;padding:12px}
.step b{display:inline-block;width:22px;height:22px;line-height:22px;text-align:center;border-radius:999px;background:var(--accent);color:#fff;font-size:12px;margin-right:6px}
.proxy-box{display:flex;flex-wrap:wrap;gap:14px;align-items:center;background:#f8fafd;border:1px dashed #93c5fd;border-radius:14px;padding:14px;margin:10px 0}
.proxy-meta{flex:1;min-width:210px}
.mono{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;background:#eef3fa;padding:3px 7px;border-radius:6px;font-size:13px}
.svg-guide{width:188px;max-width:100%;flex-shrink:0}
pre{background:#0f172a;color:#e2e8f0;padding:12px 14px;border-radius:12px;overflow:auto;font-size:12px;line-height:1.5;max-height:260px;margin:10px 0 0}
.muted{color:var(--muted);font-size:13px}
hr{border:0;border-top:1px solid var(--line);margin:16px 0}
</style>
</head>
<body>
<div class="wrap">
  <div class="hero">
    <div>
      <h1 class="title">⛽ 秦华燃气 <span class="badge">仅只读 · MQTT Discovery</span></h1>
      <p class="sub">仅限个人账号只读数据监控；不包含且不会添加控阀、写表或缴费操作。</p>
    </div>
    <div class="actions">
      <button onclick="fnRefresh()">立即刷新</button>
      <button class="sec" onclick="fnReauth()">重新授权</button>
    </div>
  </div>

  <div id="el-mqtt-banner" class="banner warn">
    <b>未检测到 MQTT 服务：</b>Supervisor 未返回可用的 MQTT Broker（<code>services: mqtt:want</code>）。请先在加载项商店安装并启动 <b>Mosquitto broker</b>（或配置 MQTT），再重启本加载项以自动发布实体。授权抓取与脱敏诊断仍可正常使用。
  </div>
  <div id="el-captured-banner" class="banner ok">
    <b>已成功捕获并验证授权，临时代理端口已立即关闭！</b> 由于 iOS 无法远程关闭 Wi-Fi 代理，请立即在 iPhone「设置 → Wi-Fi → 当前网络 ⓘ → 配置代理」中改回 <b>关闭</b>，以免影响正常上网。
  </div>
  <div id="el-expired-banner" class="banner err">
    <b>会话已过期：</b>自动重新认证仍失败，数据实体已置为不可用（会话状态 = problem）。请点击上方「重新授权」或使用下方代理向导重新获取 openid。
  </div>

  <div class="card">
    <h2>状态总览 <span id="el-msg" class="muted"></span></h2>
    <div class="pills">
      <div class="pill"><div class="k">授权状态</div><div id="el-auth" class="v">读取中…</div></div>
      <div class="pill"><div class="k">账户（已脱敏）</div><div id="el-openid" class="v">—</div></div>
      <div class="pill"><div class="k">会话状态</div><div id="el-session" class="v">—</div></div>
      <div class="pill"><div class="k">MQTT 服务</div><div id="el-mqtt" class="v">—</div></div>
      <div class="pill"><div class="k">临时代理</div><div id="el-proxy-state" class="v">未开启</div></div>
      <div class="pill"><div class="k">最近刷新</div><div id="el-updated" class="v">—</div></div>
    </div>

    <div class="row" style="margin-top:8px">
      <div style="flex:1;min-width:200px">
        <label for="el-card-select">选择卡片（多卡自动发现，每卡对应一个 HA 设备）</label>
        <select id="el-card-select" onchange="fnSelectCard()"></select>
      </div>
      <div style="min-width:210px;padding-top:26px">
        <label style="display:flex;align-items:center;gap:8px;margin:0;cursor:pointer;color:var(--ink)">
          <input id="el-only-selected" type="checkbox" style="width:auto" onchange="fnSaveCardMode()"> 仅发布当前选中卡片到 HA
        </label>
      </div>
    </div>
    <div id="el-metrics" class="metrics"></div>
  </div>

  <div class="grid">
    <div class="card">
      <h2>引导抓取 openid 向导（iPhone）</h2>
      <div class="proxy-box">
        <div class="proxy-meta">
          <div>HTTP 代理地址：<span id="el-proxy-addr" class="mono">HA 主机:8899</span></div>
          <p class="muted" style="margin:6px 0 8px">仅允许局域网来源；仅解析 <span class="mono">*.qhgas.com</span> 明文 HTTP <span class="mono">/index.html?openid=…</span>；其他 HTTP 透明转发且不记录；HTTPS CONNECT 盲转发不解密。</p>
          <div class="row">
            <button id="el-btn-start" onclick="fnStartCapture()">开始抓取（10 分钟）</button>
            <button id="el-btn-stop" class="sec" onclick="fnStopCapture()">停止抓取</button>
            <button class="sec" onclick="fnCopyProxy()">复制代理地址</button>
          </div>
          <p id="el-capture-note" class="muted" style="margin:8px 0 0">点击「开始抓取」后端口 8899 才会临时监听，成功或超时立即关闭。</p>
        </div>
        <svg class="svg-guide" viewBox="0 0 210 170" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="iPhone Wi-Fi 代理配置示意图">
          <rect x="4" y="4" width="202" height="162" rx="16" fill="#ffffff" stroke="#cbd5e1" stroke-width="2"/>
          <rect x="16" y="16" width="178" height="24" rx="7" fill="#eaf2ff"/>
          <text x="26" y="32" font-size="11" font-weight="700" fill="#1666d8">iPhone 设置 → Wi-Fi → ⓘ</text>
          <text x="20" y="58" font-size="11" fill="#475569">HTTP 代理：选择「手动」</text>
          <rect x="18" y="67" width="174" height="26" rx="6" fill="#f8fafd" stroke="#e2e8f2"/>
          <text x="26" y="84" font-size="11" fill="#0f172a">服务器：<tspan id="el-svg-host" font-weight="700" fill="#1666d8">HA IP</tspan></text>
          <rect x="18" y="99" width="174" height="26" rx="6" fill="#f8fafd" stroke="#e2e8f2"/>
          <text x="26" y="116" font-size="11" fill="#0f172a">端口：<tspan id="el-svg-port" font-weight="700" fill="#1666d8">8899</tspan></text>
          <text x="20" y="146" font-size="10.5" fill="#b45309" font-weight="600">完成后请务必改回「关闭」</text>
        </svg>
      </div>
      <div class="steps">
        <div class="step"><b>1</b>点「开始抓取」，端口临时开启。</div>
        <div class="step"><b>2</b>iPhone Wi-Fi 设手动代理为上方地址。</div>
        <div class="step"><b>3</b>微信打开「西安秦华燃气」→ 微网厅。</div>
        <div class="step"><b>4</b>验证保存后代理秒关，手机改回「关闭」。</div>
      </div>
    </div>

    <div class="card">
      <h2>手动输入与轮询设置</h2>
      <label for="el-openid-input">粘贴微网厅链接或 28 位 openid（仅存私有 /data）</label>
      <input id="el-openid-input" type="password" autocomplete="off" placeholder="http://wkf.qhgas.com/index.html?... 或 28 位 openid">
      <div class="row" style="margin-top:10px">
        <button onclick="fnSaveOpenid()">保存并验证</button>
        <button class="sec" onclick="fnReauth()">用已存账号重新认证</button>
      </div>
      <hr>
      <label for="el-poll-minutes">轮询间隔（分钟，最低 30，默认 60 + 随机抖动）</label>
      <div class="row">
        <input id="el-poll-minutes" type="number" min="30" max="1440" value="60" style="max-width:160px">
        <button class="sec" onclick="fnSaveSettings()">保存间隔</button>
      </div>
      <hr>
      <div class="row">
        <button class="sec" onclick="fnLogs()">查看脱敏日志</button>
        <button class="sec" onclick="fnDiagnostics(false)">预览脱敏诊断</button>
        <button class="sec" onclick="fnDiagnostics(true)">下载脱敏诊断 JSON</button>
      </div>
      <pre id="el-output">诊断输出与脱敏日志将显示在这里。</pre>
    </div>
  </div>
</div>

<script>
const $ = (id) => document.getElementById(id);
let stateCache = null;

async function api(path, opts = {}) {
  const res = await fetch('./api/' + path, {
    headers: {'content-type': 'application/json'},
    ...opts
  });
  return res.json();
}

function setMsg(text) {
  $('el-msg').textContent = text || '';
}

function formatTime(v) {
  if (!v) return '—';
  return String(v).replace('T', ' ').split('+')[0].slice(0, 16);
}

function renderMetrics(card) {
  const box = $('el-metrics');
  box.replaceChildren();
  if (!card) {
    const empty = document.createElement('div');
    empty.className = 'muted';
    empty.textContent = '暂无抄表缓存数据；授权后点击「立即刷新」即可读取。';
    box.appendChild(empty);
    return;
  }
  const items = [
    ['余额', card.balance != null ? card.balance + ' 元' : '—'],
    ['当前气价', card.nowPrice != null ? card.nowPrice + ' 元/m³' : '—'],
    ['表底累计', card.total_gas != null ? card.total_gas + ' m³' : '—'],
    ['本月用气', card.monthly_gas != null ? card.monthly_gas + ' m³' : '—'],
    ['上月用气', card.last_month_gas != null ? card.last_month_gas + ' m³' : '—'],
    ['电池电压', card.battery_level != null ? card.battery_level + ' V' : '—'],
    ['信号强度', card.signal != null ? String(card.signal) : '—'],
    ['阀门状态', card.valveState || '—'],
    ['最近缴费', card.last_payment != null ? card.last_payment + ' 元' : '—'],
    ['缴费时间', formatTime(card.last_payment_time)]
  ];
  for (const [k, v] of items) {
    const el = document.createElement('div');
    el.className = 'metric';
    const kd = document.createElement('div');
    kd.className = 'k';
    kd.textContent = k;
    const vd = document.createElement('div');
    vd.className = 'v';
    vd.textContent = v;
    el.append(kd, vd);
    box.appendChild(el);
  }
}

function renderCards(data) {
  const sel = $('el-card-select');
  const cards = data.cards || [];
  const current = data.selected_card || (cards[0] ? cards[0].id : '');
  sel.replaceChildren();
  if (!cards.length) {
    const opt = document.createElement('option');
    opt.value = '';
    opt.textContent = '尚未发现燃气卡';
    sel.appendChild(opt);
    renderMetrics(null);
    return;
  }
  for (const c of cards) {
    const opt = document.createElement('option');
    opt.value = c.id;
    opt.textContent = c.label + (c.enabled ? '' : '（未发布）');
    if (c.id === current) opt.selected = true;
    sel.appendChild(opt);
  }
  const picked = cards.find((c) => c.id === current) || cards[0];
  renderMetrics(picked.summary || null);
}

async function loadStatus() {
  const x = await api('status');
  stateCache = x;
  $('el-auth').textContent = x.authorized ? '已授权' : '未授权';
  $('el-auth').className = 'v ' + (x.authorized ? 'ok' : 'warn');
  $('el-openid').textContent = x.openid || '<未配置>';
  const sessMap = {normal: ['正常', 'ok'], recovered: ['已恢复', 'ok'], expired: ['已过期', 'err']};
  const [sText, sCls] = sessMap[x.session] || [x.session, 'warn'];
  $('el-session').textContent = sText;
  $('el-session').className = 'v ' + sCls;
  $('el-mqtt').textContent = x.mqtt ? ('可用 (' + x.mqtt_target + ')') : '未发现';
  $('el-mqtt').className = 'v ' + (x.mqtt ? 'ok' : 'warn');
  $('el-mqtt-banner').classList.toggle('show', !x.mqtt);
  $('el-expired-banner').classList.toggle('show', x.session === 'expired');
  $('el-captured-banner').classList.toggle('show', x.proxy_state === 'captured');

  if (x.proxy_active) {
    $('el-proxy-state').textContent = '抓取中（剩余 ' + x.proxy_remaining + ' 秒）';
    $('el-proxy-state').className = 'v warn';
  } else if (x.proxy_state === 'captured') {
    $('el-proxy-state').textContent = '已捕获并自动关闭';
    $('el-proxy-state').className = 'v ok';
  } else if (x.proxy_state === 'timeout') {
    $('el-proxy-state').textContent = '已超时关闭';
    $('el-proxy-state').className = 'v warn';
  } else {
    $('el-proxy-state').textContent = '未开启';
    $('el-proxy-state').className = 'v';
  }
  $('el-updated').textContent = x.last_refresh || '—';
  $('el-poll-minutes').value = x.poll_minutes || 60;
  $('el-only-selected').checked = Boolean(x.only_selected_card);
  $('el-proxy-addr').textContent = x.proxy;
  const [ph, pp] = String(x.proxy || '').split(':');
  $('el-svg-host').textContent = ph || 'HA 主机';
  $('el-svg-port').textContent = pp || '8899';
  renderCards(x);
}

async function fnStartCapture() {
  const res = await api('capture', {method: 'POST'});
  $('el-capture-note').textContent = res.message;
  setMsg(res.message);
  await loadStatus();
}

async function fnStopCapture() {
  const res = await api('capture/stop', {method: 'POST'});
  $('el-capture-note').textContent = res.message;
  setMsg(res.message);
  await loadStatus();
}

async function fnCopyProxy() {
  const text = $('el-proxy-addr').textContent;
  try {
    await navigator.clipboard.writeText(text);
    setMsg('已复制代理地址 ' + text);
  } catch {
    setMsg('请手动复制：' + text);
  }
}

async function fnSaveOpenid() {
  const val = $('el-openid-input').value.trim();
  if (!val) { setMsg('请先输入链接或 openid'); return; }
  const res = await api('openid', {method: 'POST', body: JSON.stringify({openid: val})});
  $('el-openid-input').value = '';
  $('el-output').textContent = res.message;
  setMsg(res.message);
  await loadStatus();
}

async function fnReauth() {
  const res = await api('reauth', {method: 'POST'});
  $('el-output').textContent = res.message;
  setMsg(res.message);
  await loadStatus();
}

async function fnRefresh() {
  const res = await api('refresh', {method: 'POST'});
  setMsg(res.message);
  setTimeout(loadStatus, 1500);
}

async function fnSaveSettings() {
  const poll = Number($('el-poll-minutes').value || 60);
  const res = await api('settings', {method: 'POST', body: JSON.stringify({poll_minutes: poll})});
  $('el-output').textContent = res.message;
  setMsg(res.message);
  await loadStatus();
}

async function fnSelectCard() {
  const selected = $('el-card-select').value;
  await api('settings', {method: 'POST', body: JSON.stringify({selected_card: selected})});
  await loadStatus();
}

async function fnSaveCardMode() {
  const selected = $('el-card-select').value;
  const onlySel = $('el-only-selected').checked;
  const res = await api('settings', {method: 'POST', body: JSON.stringify({selected_card: selected, only_selected_card: onlySel})});
  setMsg(res.message);
  await loadStatus();
}

async function fnLogs() {
  const res = await api('logs');
  $('el-output').textContent = JSON.stringify(res, null, 2);
}

async function fnDiagnostics(download) {
  const res = await api('diagnostics');
  const text = JSON.stringify(res, null, 2);
  $('el-output').textContent = text;
  if (download) {
    const blob = new Blob([text], {type: 'application/json'});
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'qhgas-diagnostics-redacted.json';
    a.click();
    URL.revokeObjectURL(a.href);
  }
}

loadStatus();
setInterval(() => { if (stateCache && stateCache.proxy_active) loadStatus(); }, 4000);
</script>
</body>
</html>
"""
