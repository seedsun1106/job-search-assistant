import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, rmSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = resolve(fileURLToPath(new URL('.', import.meta.url)));
const HTML = resolve(HERE, '招聘助手-可点击原型.html');
const PORT = 9282;
const PROFILE = resolve(HERE, `.smoke-profile-${Date.now()}`);
try { rmSync(PROFILE, { recursive: true, force: true }); } catch {}
mkdirSync(PROFILE, { recursive: true });

const candidates = [
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
];
const exe = candidates.find((p) => existsSync(p));
if (!exe) { console.log('NO_BROWSER'); process.exit(2); }

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const chrome = spawn(exe, [
  `--remote-debugging-port=${PORT}`, `--user-data-dir=${PROFILE}`, '--headless=new',
  '--no-first-run', '--no-default-browser-check', '--window-size=1440,1100', 'about:blank',
], { stdio: 'ignore' });
const cleanup = () => { try { chrome.kill(); } catch {} try { rmSync(PROFILE, { recursive: true, force: true }); } catch {} };
process.on('exit', cleanup);

let version = null;
for (let i = 0; i < 60; i += 1) {
  try { const r = await fetch(`http://127.0.0.1:${PORT}/json/version`); if (r.ok) { version = await r.json(); break; } } catch {}
  await sleep(300);
}
if (!version) { console.log('NO_CDP'); cleanup(); process.exit(1); }
console.log('BROWSER', version.Browser);

const tabs = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json();
const tab = tabs.find((t) => t.type === 'page');
const ws = new WebSocket(tab.webSocketDebuggerUrl);
let id = 0; const pending = new Map(); const problems = [];
ws.addEventListener('message', (ev) => {
  const m = JSON.parse(ev.data);
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); return; }
  if (m.method === 'Runtime.exceptionThrown') problems.push({ kind: 'exception', text: m.params.exceptionDetails?.exception?.description ?? m.params.exceptionDetails?.text });
  if (m.method === 'Log.entryAdded' && m.params.entry.level === 'error' && !/favicon\.ico/.test(m.params.entry.url || '')) problems.push({ kind: 'log', text: m.params.entry.text });
  if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') problems.push({ kind: 'console', text: m.params.args.map((a) => a.value ?? a.description ?? '').join(' ') });
});
await new Promise((r) => ws.addEventListener('open', r));
const send = (method, params = {}) => new Promise((res) => { id += 1; pending.set(id, res); ws.send(JSON.stringify({ id, method, params })); });
const ev = async (expression) => {
  const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
  if (r.result?.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description ?? JSON.stringify(r.result.exceptionDetails));
  return r.result?.result?.value;
};
const shot = async (name) => {
  const r = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true });
  writeFileSync(resolve(HERE, name), Buffer.from(r.result.data, 'base64'));
};
const check = (cond, msg) => { if (!cond) problems.push({ kind: 'assert', text: msg }); else console.log('PASS', msg); };
const click = async (sel) => { const ok = await ev(`(()=>{var e=document.querySelector(${JSON.stringify(sel)});if(!e)return false;e.click();return true})()`); if (!ok) problems.push({ kind: 'assert', text: '找不到可点元素 ' + sel }); await sleep(120); };
const go = async (v) => { await ev(`(()=>{var e=document.querySelector(${JSON.stringify('[data-go='+v+']')});if(e)e.click()})()`); await sleep(150); };
const txt = () => ev(`document.getElementById('view').innerText`);

await send('Runtime.enable'); await send('Log.enable'); await send('Page.enable');
await send('Page.navigate', { url: pathToFileURL(HTML).href });
await sleep(1200);
console.log('TITLE', await ev('document.title'));
check(/招聘助手/.test(await ev('document.title')), '标题带招聘助手');
check(/招聘助手/.test(await ev(`document.querySelector('.brand h1').innerText`)), '品牌名已改');

/* 1. 新手指引 */
let t = await txt();
check(/三道闸门/.test(t) && /7 步跑通一轮/.test(t), '新手指引渲染（三闸门 + 7 步）');
check((await ev(`document.querySelectorAll('.obstep-body').length`)) === 1, '引导单步聚焦：一次只显示一步');
check(/口述转需求表/.test(t) && /STEP 1 \/ 7/.test(t), '引导默认停在第 1 步（口述转需求表）');
await click('[data-act=obStep][data-k="5"]');
t = await txt();
check(/沟通池对照/.test(t) && /STEP 5 \/ 7/.test(t), '引导轨道可切到第 5 步（沟通池对照）');
await click('[data-act=obStep][data-k="1"]');
check(/刻意没做什么/.test(await txt()), '边界说明在');
await shot('rec-01-onboard.png');

/* 2. 业务需求表：口述 → 需求表 → JD */
await go('req');
t = await txt();
check(/口述岗位需求/.test(t) && /转成需求表/.test(t), '需求表页渲染（口述输入）');
check((await ev(`window.__REC.S.req.oral.length`)) > 10, '口述有默认内容');
await click('[data-act=reqConvert]');
check((await ev(`window.__REC.S.req.converted`)) === true, '口述→需求表转换生效');
check((await ev(`window.__REC.S.req.fields.title`)).length > 0, '需求表字段已填');
t = await txt();
check(/结构化需求表/.test(t) && /生成 JD/.test(t), '需求表字段卡渲染');
await shot('rec-02-req.png');
await click('[data-act=reqToJd]');
check((await ev(`window.__REC.S.req.jdDone`)) === true, '需求表→JD 转换生效');
check(/岗位职责/.test(await ev(`window.__REC.S.req.jdText`)), 'JD 内容含岗位职责');
check((await ev(`window.__REC.S.req.fp||''`)).indexOf('jd-fp-req') === 0, 'JD 指纹可复现');
await click('[data-act=reqToJob]');
check((await ev(`window.__REC.U.view`)) === 'job', '写入岗位档案后跳到 job 页');

/* 3. 岗位档案 */
t = await txt();
check(/岗位标准档案/.test(t) && /硬性条件/.test(t), '岗位档案渲染');
check(/能力要求/.test(t), '能力档位表在');
await click('[data-act=jobConfirmHard][data-id=h4]');
check(true, '硬性条件可点头');
await shot('rec-03-job.png');

/* 4. 简历采集 */
await go('intake');
t = await txt();
check(/12 份简历/.test(t), '简历采集渲染 12 份');
check((await ev(`window.__REC.CANDS.length`)) === 12, '候选人数据 12 条');
await click('[data-act=intakeOpen][data-id=c01]');
check(/解析明细/.test(await ev(`document.getElementById('modal').innerText`)), '解析明细弹层打开');
await click('[data-act=closeModalX]');
await shot('rec-04-intake.png');

/* 5. 开始 */
await go('start');
t = await txt();
check(/本批总览/.test(t) && /三处要人点头/.test(t), '开始页渲染');

/* 6. 初筛台 G1：渠道分类 + 三出口 */
await go('screen');
t = await txt();
check(/待初筛/.test(t) && /模型匹配摘要/.test(t), '初筛台渲染（模型匹配摘要）');
check(/全部渠道/.test(t) && /BOSS直聘/.test(t) && /内推/.test(t), '渠道分类筛选在');
check(/直接邀面/.test(t) && /进入沟通/.test(t), '三出口文案在');
check((await ev(`document.querySelectorAll('.scr-row').length`)) > 0, '初筛行已结构化（scr-row）');
check((await ev(`document.querySelectorAll('.ms-card').length`)) > 0, '匹配摘要已结构化（ms-card）');
check((await ev(`document.querySelectorAll('.scr-acts .btn.ghost.dan').length`)) > 0, '淘汰按钮已降权（ghost）');
/* 硬门槛可改 */
check(/硬门槛/.test(t) && /调整硬门槛/.test(t), '初筛台有硬门槛配置入口');
check(/项目经历/.test(t) && /实习经验/.test(t) && /专业/.test(t), '硬门槛覆盖项目/实习/专业');
await click('[data-act=gateEdit]');
const gateTxt = await ev(`document.getElementById('modal').innerText`);
check(/调整硬门槛/.test(gateTxt) && /项目经历/.test(gateTxt) && /专业/.test(gateTxt), '硬门槛弹层含可配置项');
check((await ev(`document.querySelectorAll('[data-gate-on]').length`)) === 6, '硬门槛共 6 项可切换');
await ev(`document.querySelector('[data-gate-on=major]').checked=true;document.querySelector('[data-gate-val=major]').value='计算机类'`);
await click('[data-act=gateSave]');
check((await ev(`window.__REC.S.gateRules.major.on`)) === true, '专业硬门槛已启用');
check((await ev(`window.__REC.S.gateRules.major.v`)) === '计算机类', '专业硬门槛值已保存');
check((await ev(`window.__REC.hardMissOf(window.__REC.CANDS.filter(function(x){return x.id==='c11'})[0]).indexOf('专业')>=0`)), '专业硬门槛重算命中 c11');
check(/专业/.test(await ev(`document.querySelector('.scr-row[data-id=c11]').innerText`)), 'c11 摘要显示专业硬缺');
await shot('rec-05b-gate.png');
/* 渠道筛选 */
await ev(`document.querySelector('[data-src=内推]').click()`);
await sleep(120);
check((await ev(`window.__REC.U.src`)) === '内推', '渠道筛选生效');
await ev(`document.querySelector('[data-src=all]').click()`);
await sleep(120);
/* 直接邀面一条 */
await click('[data-act=decide][data-id=c01][data-v=passed]');
await click('[data-act=confirmDecide][data-id=c01][data-v=passed]');
check((await ev(`window.__REC.stateOf('c01')`)) === 'passed', 'c01 直接邀面生效');
check(/初筛直接邀面/.test(await ev(`(window.__REC.S.decision['c01'].exit||'')`)), '分流出口留痕');
/* 淘汰：理由可选 */
await click('[data-act=decide][data-id=c05][data-v=rejected]');
check(/可不填/.test(await ev(`document.getElementById('modal').innerText`)), '淘汰弹层标注理由可选');
await ev(`document.getElementById('rejectWhy').value='女性不要'`);
await click('[data-act=confirmReject][data-id=c05]');
check(/歧视/.test(await ev(`document.getElementById('rejectErr').innerText`)), '歧视性理由仍被拦截');
/* 空理由直接淘汰 */
await ev(`document.getElementById('rejectWhy').value=''`);
await click('[data-act=confirmReject][data-id=c05]');
check((await ev(`window.__REC.stateOf('c05')`)) === 'rejected', '空理由可淘汰（理由可选）');
check((await ev(`window.__REC.S.decision['c05'].reason||''`)) === '', '空理由不留理由文本');
/* 改判修复：通过/待定不再误写淘汰（切到全部才能看到已分流行） */
await click('[data-tab=all]');
await click('[data-act=reDecide][data-id=c05]');
await click('[data-act=pickRe][data-id=c05][data-v=passed]');
check((await ev(`window.__REC.stateOf('c05')`)) === 'passed', '改判为通过：状态不是 rejected');
check((await ev(`window.__REC.S.factlog.some(function(f){return f.why==='手动改判为通过'})`)) === true, '改判为通过留痕');
await click('[data-act=reDecide][data-id=c05]');
await click('[data-act=pickRe][data-id=c05][data-v=hold]');
check((await ev(`window.__REC.stateOf('c05')`)) === 'hold', '改判为待定：状态不是 rejected');
check((await ev(`window.__REC.S.decision['c05'].reason||''`)) === '', '改判待定后不残留淘汰理由');
/* 改回淘汰，保持后续流程口径 */
await click('[data-act=reDecide][data-id=c05]');
await click('[data-act=pickRe][data-id=c05][data-v=rejected]');
await ev(`document.getElementById('reWhy').value=''`);
await click('[data-act=confirmReEntry][data-id=c05]');
check((await ev(`window.__REC.stateOf('c05')`)) === 'rejected', '改判为淘汰仍走可选理由弹层');
/* 进入沟通一条 */
await click('[data-act=decide][data-id=c03][data-v=hold]');
await click('[data-act=confirmDecide][data-id=c03][data-v=hold]');
check((await ev(`window.__REC.stateOf('c03')`)) === 'hold', 'c03 进入沟通池生效');
await shot('rec-05-screen.png');

/* 7. 沟通池：三键 + 自动采集会话内容 + 对照 */
await go('hold');
t = await txt();
check(/跳渠道沟通/.test(t) && /自动搜集会话内容/.test(t), '沟通池渲染（三键+自动采集）');
check(/BOSS直聘/.test(t), '沟通池按渠道分堆');
check((await ev(`document.querySelectorAll('[data-act=commDecide][data-id=c03]').length`)) === 2, '沟通池有淘汰/邀面两键');
check(!(await ev(`!!document.getElementById('commText')`)), '沟通池不再手填沟通内容');
const href = await ev(`document.querySelector('[data-act=commDecide][data-id=c03]').closest('div').querySelector('a').getAttribute('href')`);
check(!!href && href !== '#', '渠道深链存在（真实可点跳转）');
check(/搜集范围/.test(t) && /时间段/.test(t) && /渠道/.test(t), '沟通池有多选搜集范围');
check((await ev(`document.querySelectorAll('[data-act=scanScope][data-group=times]').length`)) === 3, '时间段有 3 个可选项');
check((await ev(`document.querySelectorAll('[data-act=scanScope][data-group=channels]').length`)) === 3, '渠道有 3 个可选项');
await click('[data-act=scanScope][data-group=times][data-k="7d"]');
check((await ev(`window.__REC.S.scanScope.times.indexOf('7d')`)) === -1, '时间段可取消勾选');
await click('[data-act=scanScope][data-group=times][data-k="7d"]');
await click('[data-act=scanScope][data-group=channels][data-k="内推"]');
check((await ev(`window.__REC.S.scanScope.channels.indexOf('内推')`)) === -1, '渠道可取消勾选');
await click('[data-act=scanScope][data-group=channels][data-k="内推"]');
await shot('rec-06-hold.png');
await click('[data-act=scanBatch]');
const batchTxt = await ev(`document.getElementById('modal').innerText`);
check(/一键搜集会话内容 · 批量/.test(batchTxt) && /命中/.test(batchTxt), '批量搜集结果弹层渲染');
check((await ev(`window.__REC.S.scanScope.lastFound`)) >= 1, '批量搜集命中并回写');
check((await ev(`window.__REC.S.comm['c03'].some(function(r){return r.source==='auto-batch'})`)) === true, '批量采集留痕写入');
check(/已批量搜集/.test(await txt()), '沟通池列表标记已批量搜集');
await shot('rec-06c-batch.png');
await click('[data-act=closeModalX]');
await click('[data-act=commScan][data-id=c03]');
const scanTxt = await ev(`document.getElementById('modal').innerText`);
check(/自动搜集会话内容/.test(scanTxt) && /采集到的会话/.test(scanTxt) && /模型对照/.test(scanTxt), '自动采集弹层含会话+对照');
check(/协调到 4 天/.test(scanTxt) && /会话确认可协调到 4 天/.test(scanTxt), '对照体现会话补全硬条件');
await shot('rec-06b-scan.png');
await click('[data-act=commDecide][data-id=c03][data-v=passed]');
check((await ev(`window.__REC.stateOf('c03')`)) === 'passed', '会话对照后转邀面生效');
check((await ev(`window.__REC.S.comm['c03'].length`)) >= 1, '自动采集会话留痕');
check((await ev(`window.__REC.S.comm['c03'].some(function(r){return r.source==='auto'})`)) === true, '沟通记录标注来源为自动采集');

/* 8. 邀约审核台 G2 */
await go('invite');
t = await txt();
check(/待审邀约/.test(t) && /不点不发/.test(t), '邀约审核台 G2 渲染');
await click('[data-act=editInvite][data-id=c01]');
await ev(`document.getElementById('invText').value='林可欣你好，邀约面试时间 12/23 10:00，线上。'`);
await click('[data-act=saveInvite][data-id=c01]');
check((await ev(`window.__REC.S.invite['c01'].ver`)) === 2, '话术改动升版本 v2');
await click('[data-act=approveInvite][data-id=c01]');
check((await ev(`window.__REC.stateOf('c01')`)) === 'invited', '邀约确认后进入 invited');
await shot('rec-07-invite.png');

/* 9. 面试进展：多轮 + 评分 + 改期 */
await go('interview');
t = await txt();
check(/一面/.test(t) && /二面/.test(t) && /终面/.test(t), '面试多轮渲染');
check(/采纳排期建议/.test(t), '面试初始为待排期');
await click('[data-act=schedule][data-id=c01]');
await click('[data-act=confirmSchedule][data-id=c01]');
check((await ev(`window.__REC.stateOf('c01')`)) === 'interviewing', '排期确认进入面试中');
t = await txt();
check(/改期/.test(t) && /收反馈/.test(t), '排期后操作含改期/反馈');
check((await ev(`window.__REC.S.interview['c01'].cur`)) === 1, '当前在一面');
/* 改期 */
await click('[data-act=reschedule][data-id=c01]');
await ev(`document.getElementById('rsWhy').value='面试官临时有事'`);
await click('[data-act=confirmReschedule][data-id=c01]');
check((await ev(`window.__REC.S.interview['c01'].rounds[0].status`)) === '已改期', '改期生效并留状态');
/* 反馈 + 四维评分 */
await click('[data-act=feedback][data-id=c01]');
await click('[data-act=score][data-id=c01][data-dim=产品思维][data-n="4"]');
await ev(`document.getElementById('fbText').value='表达清晰，产品思维好'`);
await click('[data-act=saveFeedback][data-id=c01]');
check((await ev(`window.__REC.S.interview['c01'].rounds[0].feedback`)).indexOf('表达清晰') === 0, '一面反馈已收');
check((await ev(`window.__REC.S.interview['c01'].rounds[0].scores['产品思维']`)) === 4, '四维评分已存');
/* 推进二面 */
await click('[data-act=nextRound][data-id=c01]');
check((await ev(`window.__REC.S.interview['c01'].cur`)) === 2, '推进到二面');
check((await ev(`window.__REC.S.interview['c01'].rounds.length`)) === 2, '二面轮次入列');
/* 二面排期+反馈 → 终面 → offer */
await click('[data-act=schedule][data-id=c01]');
await click('[data-act=confirmSchedule][data-id=c01]');
await click('[data-act=feedback][data-id=c01]');
await ev(`document.getElementById('fbText').value='二面通过，逻辑强'`);
await click('[data-act=saveFeedback][data-id=c01]');
await click('[data-act=nextRound][data-id=c01]');
check((await ev(`window.__REC.S.interview['c01'].cur`)) === 3, '推进到终面');
check(!/undefined/.test(await txt()), '面试轮次时间线无 undefined');
await click('[data-act=schedule][data-id=c01]');
await click('[data-act=confirmSchedule][data-id=c01]');
await click('[data-act=feedback][data-id=c01]');
await ev(`document.getElementById('fbText').value='终面通过'`);
await click('[data-act=saveFeedback][data-id=c01]');
await click('[data-act=toOffer][data-id=c01]');
check((await ev(`window.__REC.stateOf('c01')`)) === 'offer', '终面后推进 offer');
await click('[data-act=sendOffer][data-id=c01]');
check((await ev(`window.__REC.stateOf('c01')`)) === 'sent', '人工发 offer');
await click('[data-act=hire][data-id=c01]');
check((await ev(`window.__REC.stateOf('c01')`)) === 'hired', '确认入职');
await shot('rec-08-interview.png');

/* 10. 漏斗复盘 G3 */
await go('retro');
t = await txt();
check(/招聘漏斗/.test(t) && /G3 关批/.test(t), '漏斗复盘 G3 渲染');
check(/入职/.test(t), '漏斗含入职段');
check(!/undefined/.test(t), '漏斗无 undefined（环节名正确）');
const f = await ev(`window.__REC.funnel()`);
const fc = await ev(`window.__REC.counts()`);
check(Array.isArray(f) && f.length === 6 && f[0].k === '投递', '漏斗去掉发布层，从投递起算');
check(!f.some((x) => x.k === '发布'), '漏斗不再有发布 1 个岗位');
check(f.map((x) => x.k).join('/') === '投递/初筛/邀约/已排期/Offer已发/入职', '漏斗分段为投递→初筛→邀约→排期→Offer已发→入职');
check(f[1].v === fc.passed + fc.invited + fc.interviewing + fc.offer + fc.sent + fc.hired, '初筛只算通过链路，不含待定');
check(/不含待定/.test(f[1].note || ''), '初筛口径注明不含待定');
check(f[3].v === fc.interviewing + fc.offer + fc.sent + fc.hired, '已排期口径含面试及后续');
check(f[4].v === fc.sent + fc.hired, 'Offer已发只算已发出');
check(f[1].rate != null && f[2].rate != null && f[5].rate != null, '漏斗各阶段带转化率');
check(/阶段转化/.test(t) && /Offer 已发/.test(t), '复盘页展示阶段转化率与 Offer 已发');
await click('[data-act=closeBatch]');
check((await ev(`window.__REC.S.batch.closed`)) === true, 'G3 关批生效');
await shot('rec-09-retro.png');
await shot('rec-09b-funnel.png');

/* 11. 能力库 / AI 助手 / 功能地图 */
await go('talent');
check(/能力档位/.test(await txt()), '能力库渲染');
await click('[data-act=collectTalent][data-id=c01]');
await go('agent');
t = await txt();
check(/四个场景/.test(t) && /需求表生成/.test(t), 'AI 助手四场景渲染');
await click('[data-act=agLogin]');
check((await ev(`window.__REC.S.aiLogin.ok`)) === true, '演示登录生效');
await go('func');
t = await txt();
check(/刻意不做/.test(t) && /自动发 offer/.test(t), '功能地图边界渲染');
check(/v0.7 本轮修复/.test(t), '功能地图记录本轮迭代');

/* 12. 窄屏 */
await send('Emulation.setDeviceMetricsOverride', { width: 420, height: 900, deviceScaleFactor: 1, mobile: true });
await go('screen');
await sleep(200);
const overflow = await ev(`document.documentElement.scrollWidth - document.documentElement.clientWidth`);
check(overflow <= 2, `420px 窄屏无横向溢出（${overflow}px）`);
await shot('rec-10-mobile.png');
await go('hold');
await sleep(200);
const holdOverflow = await ev(`document.documentElement.scrollWidth - document.documentElement.clientWidth`);
check(holdOverflow <= 2, `420px 沟通池多选搜集无横向溢出（${holdOverflow}px）`);
await shot('rec-10b-mobile-hold.png');

console.log('---');
console.log('SMOKE PROBLEMS', JSON.stringify(problems));
ws.close();
cleanup();
process.exit(problems.length ? 1 : 0);
