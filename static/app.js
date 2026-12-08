// 아울아이(QR 피싱 분석기) 화면 동작
const $ = (id) => document.getElementById(id);
const views = ["input-view", "loading-view", "result-view"];
const show = (id) => {
  views.forEach((v) => ($(v).hidden = v !== id));
  // 결과 화면에는 아래에 붙는 버튼 영역(다른 QR 검사 / 페이지로 이동)이 있으므로, 도움말 버튼이 가리지 않게 위로 올린다.
  document.body.classList.toggle("on-result", id === "result-view");
};

// ---------- 사용 방법 (오른쪽 아래 물음표 버튼 → 열고 닫는 안내 창) ----------
// 스크롤이 남아 있으면 창 아래쪽이 흐려져 '더 있어요'를 알려 준다. 맨 아래에 닿았거나 스크롤이 필요 없으면 흐림을 뺀다.
function updateHelpFade() {
  const b = $("help-body");
  $("help-panel").classList.toggle("at-end", b.scrollHeight - b.scrollTop - b.clientHeight < 4);
}
// 탭: faq(FAQ) / guide(사용법) / contact(1:1 문의)
function setTab(name) {
  document.querySelectorAll(".help-tab").forEach((t) => t.setAttribute("aria-selected", String(t.dataset.tab === name)));
  document.querySelectorAll(".help-pane").forEach((p) => (p.hidden = p.id !== `pane-${name}`));
  $("help-body").scrollTop = 0;
  updateHelpFade();
}
function setHelp(open, tab) {
  $("help-panel").hidden = !open;
  $("help-fab").setAttribute("aria-expanded", String(open));
  $("help-fab").setAttribute("aria-label", open ? "도움말 닫기" : "도움말 열기");
  if (open) { if (tab) setTab(tab); else updateHelpFade(); }
}
document.querySelectorAll(".help-tab").forEach((t) => t.addEventListener("click", () => setTab(t.dataset.tab)));
// 화면 곳곳의 '자세히' 같은 링크: 누르면 도움말 창이 해당 탭으로 열린다 (data-help-tab="faq" 등)
document.querySelectorAll("[data-help-tab]").forEach((b) => b.addEventListener("click", () => setHelp(true, b.dataset.helpTab)));
$("help-body").addEventListener("scroll", updateHelpFade);
window.addEventListener("resize", updateHelpFade);
$("help-fab").addEventListener("click", () => setHelp($("help-panel").hidden));
$("help-close").addEventListener("click", () => setHelp(false));
document.addEventListener("keydown", (e) => { if (e.key === "Escape") setHelp(false); });

// ---------- 1:1 문의 ----------
// 보내기를 누르면 사용자의 메일 앱이 '받는 사람·제목·내용'이 채워진 채로 열린다. (서버를 거치지 않으므로 서버 코드·키가 필요 없다)
// CONTACT_EMAIL: 문의를 받을 메일 주소. 비어 있으면 '준비 중' 안내만 보여 주고, 적은 내용은 지우지 않는다.
// 지금 값은 임시 주소다(example.com 은 실제로 메일이 가지 않는 예시용 주소). 실제로 문의를 받으려면 팀 메일 주소로 바꾼다.
const CONTACT_EMAIL = "owleye.help@example.com";
$("contact-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const msg = $("contact-msg");
  const say = (text, err = false) => { msg.textContent = text; msg.classList.toggle("err", err); };
  const text = $("contact-text").value.trim();
  if (text.length < 5) return say("문의 내용을 5자 이상 입력해 주십시오.", true);
  if (!CONTACT_EMAIL) return say("문의 접수 기능은 준비 중입니다. 입력하신 내용은 유지됩니다.");
  const subject = `[아울아이 문의] ${$("contact-kind").value}`;
  const body = `${text}\n\n---\n문의 종류: ${$("contact-kind").value}\n보낸 화면: ${location.origin}`;
  location.href = `mailto:${CONTACT_EMAIL}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
  say("메일 작성 화면이 열렸습니다. 메일을 전송하시면 문의가 접수됩니다.");
});
const setMsg = (text) => ($("input-msg").textContent = text || "");

const ICONS = {
  safe: '<svg viewBox="0 0 24 24"><path d="M12 3 5 6v5c0 4.6 3 8.4 7 9.5 4-1.1 7-4.9 7-9.5V6l-7-3Z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/><path d="m8.5 12 2.5 2.5 4.5-5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  caution: '<svg viewBox="0 0 24 24"><path d="M12 4 2.8 19.5h18.4L12 4Z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/><path d="M12 10v4.5M12 17.2v.1" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg>',
  danger: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="2"/><path d="m9 9 6 6m0-6-6 6" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg>',
  // 확인 불가: 동그라미 안 물음표 (접속 실패로 판정할 근거가 부족할 때)
  unknown: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="2"/><path d="M9.5 9.5a2.6 2.6 0 1 1 3.8 2.3c-.8.5-1.3 1-1.3 2M12 17v.1" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg>',
};

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// ---------- 로딩 문구: 기다리는 동안 단계 문구가 바뀐다 ----------
// 서버가 한 번에 처리하므로 실제 진행률은 아니다. 기다리는 동안 무엇을 하는 중인지 알려 주는 안내 문구다.
const LOADING_STEPS = ["링크를 따라가고 있어요…", "피싱 신고 목록을 확인하고 있어요…", "페이지를 읽고 AI가 살펴보고 있어요…", "거의 다 됐어요…"];
function startLoadingText() {
  const el = $("loading-text");
  let i = 0;
  el.textContent = LOADING_STEPS[0];
  const timer = setInterval(() => {
    i = Math.min(i + 1, LOADING_STEPS.length - 1);
    el.textContent = LOADING_STEPS[i];
  }, 2500);
  return () => clearInterval(timer);
}

// ---------- 숫자가 0에서 올라가는 효과 (움직임을 줄이는 설정이면 바로 표시) ----------
function countUp(el, to, ms = 800) {
  cancelAnimationFrame(el._raf);
  clearTimeout(el._done);
  const reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (reduce || !to) { el.textContent = to; return; }
  el.textContent = 0;
  const delay = 450;  // 막대가 차오르기 시작하는 시점에 맞춘다
  const t0 = performance.now() + delay;
  const step = (t) => {
    const p = Math.max(0, Math.min((t - t0) / ms, 1));
    el.textContent = Math.round(to * (1 - Math.pow(1 - p, 3)));
    if (p < 1) el._raf = requestAnimationFrame(step);
  };
  el._raf = requestAnimationFrame(step);
  // 안전장치: 화면 갱신이 느리거나 멈춰도(백그라운드 탭 등) 끝나는 시점에는 반드시 정확한 값을 보여 준다.
  el._done = setTimeout(() => { cancelAnimationFrame(el._raf); el.textContent = to; }, delay + ms + 100);
}

// ---------- 서버 요청 공통 ----------
// 서버에 연결 자체가 안 되면 브라우저는 "Failed to fetch"라는 영어 오류만 준다.
// (서버가 잠들었다 깨는 중·다시 배포되는 중·인터넷이 잠깐 끊긴 경우)
// 그래서 3초 뒤 한 번 더 시도하고, 그래도 안 되면 무엇을 하면 되는지 한국어로 안내한다.
const NET_ERROR = "서버에 연결하지 못했어요. 인터넷 연결을 확인하고 잠시 후 다시 시도해 주세요.";
const SERVER_BUSY = "서버가 잠시 응답하지 않아요. 1분쯤 뒤에 다시 시도해 주세요.";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function callApi(path, options, failMsg) {
  let res;
  for (let attempt = 0; ; attempt++) {
    try { res = await fetch(path, options); break; }
    catch (e) {
      if (attempt >= 1) throw new Error(NET_ERROR);
      await sleep(3000);
    }
  }
  let data = null;
  try { data = await res.json(); } catch (e) { /* 서버 앞단이 JSON이 아닌 오류 화면을 준 경우 */ }
  if (data === null) throw new Error(res.ok ? failMsg : SERVER_BUSY);
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : failMsg);
  return data;
}

// ---------- 분석 요청 ----------
async function analyze(url, imageId = null) {
  stopCamera();
  setMsg("");
  show("loading-view");
  window.scrollTo({ top: 0 });
  const stopLoadingText = startLoadingText();
  try {
    const data = await callApi("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url, image_id: imageId }),
    }, "분석에 실패했습니다.");
    renderResult(data);
    saveResult(data);
    show("result-view");
    setupGo(data, { auto: true });
  } catch (e) {
    show("input-view");
    // 검사를 시작할 때 카메라를 껐으므로, 다시 찍으려면 카메라 버튼을 눌러야 한다는 것도 알려 준다.
    setMsg(`${e.message} 다시 검사하려면 카메라 버튼을 누르거나 '다른 방법으로 검사'를 이용하세요.`);
  } finally {
    stopLoadingText();
  }
}

async function uploadImage(blob, decode) {
  const fd = new FormData();
  fd.append("file", blob, "image.jpg");
  fd.append("decode", decode ? "true" : "false");
  return callApi("/api/image", { method: "POST", body: fd }, "이미지를 처리하지 못했습니다.");
}

// ---------- URL 직접 입력 ----------
$("url-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const url = $("url-input").value.trim();
  if (!url) return setMsg("검사할 링크를 입력하세요.");
  analyze(url);
});

// ---------- 이미지 업로드 / 드래그 앤 드롭 ----------
const drop = $("drop");
["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
drop.addEventListener("drop", (e) => e.dataTransfer.files[0] && handleFile(e.dataTransfer.files[0]));
$("file").addEventListener("change", (e) => e.target.files[0] && handleFile(e.target.files[0]));

async function handleFile(file) {
  setMsg("");
  $("code-choices").hidden = true;
  if (!file.type.startsWith("image/")) return setMsg("이미지 파일만 올릴 수 있습니다.");
  try {
    const { image_id, codes } = await uploadImage(file, true);
    if (codes.length === 0) {
      setMsg("이미지에서 QR코드를 찾지 못했습니다. QR이 선명하게 보이는 사진을 올려 주세요.");
    } else if (codes.length === 1) {
      pickCode(codes[0], image_id);
    } else {
      showChoices(codes, image_id);
    }
  } catch (e) {
    setMsg(e.message);
  } finally {
    $("file").value = "";
  }
}

// QR이 여러 개일 때: 주소 목록을 보여 주고 검사할 것을 고르게 한다. (사진 올리기·카메라 공통)
function showChoices(codes, imageId) {
  $("code-list").innerHTML = "";
  codes.forEach((c) => {
    const li = document.createElement("li");
    const btn = document.createElement("button");
    btn.textContent = c.text;
    btn.className = "mono";
    btn.onclick = () => pickCode(c, imageId);
    li.appendChild(btn);
    $("code-list").appendChild(li);
  });
  $("code-choices").hidden = false;
  $("code-choices").scrollIntoView({ block: "center" });
}

// 웹 주소가 아닌 QR(앱 실행·문자·Wi-Fi 등)은 검사 대상 밖이다. (서버 app/urls.py 의 NOT_WEB_MESSAGE 와 같은 문구)
const NOT_WEB = "웹사이트 주소가 아닌 QR입니다(앱 실행·문자·Wi-Fi 등). 이 서비스의 검사 대상이 아니니, 출처를 모르면 열지 마세요.";

function pickCode(code, imageId) {
  if (!code.is_url) return setMsg(`${NOT_WEB} (QR 내용: ${code.text})`);
  $("code-choices").hidden = true;
  analyze(code.text, imageId);
}

// ---------- 카메라 스캔 ----------
let stream = null;
let scanning = false;

$("camera-start").addEventListener("click", () => startCamera());

// ---------- 화면 확대(1배·2배·3배) ----------
// 렌즈 줌이 아니라 '화면 확대'다. 화면에는 가운데를 키워 보여 주고 QR도 그 부분에서 찾지만,
// 서버에 올리는 사진은 확대하지 않은 넓은 원본이다. → 멀리서도 작은 QR을 읽으면서 안내문(맥락)은 그대로 남는다.
let zoom = 1;
function setZoom(z) {
  zoom = z;
  $("video").style.transform = z === 1 ? "" : `scale(${z})`;
  document.querySelectorAll("#zoom button").forEach((b) => b.setAttribute("aria-pressed", String(Number(b.dataset.zoom) === z)));
}
document.querySelectorAll("#zoom button").forEach((b) => b.addEventListener("click", () => setZoom(Number(b.dataset.zoom))));

function setCameraUI(on) {
  $("zoom").hidden = !on;
  $("camera-idle").hidden = on;
  $("camera-hint").hidden = !on;
  $("video").hidden = !on;
  $("scan-line").hidden = !on;  // 카메라가 켜져 있을 때만 스캔 선을 보여 준다
}

// auto: 첫 화면에서 자동으로 켜는 경우. 실패하면 조용히 '카메라 켜기' 버튼만 보여 준다.
async function startCamera({ auto = false } = {}) {
  if (stream) return;
  setMsg("");
  $("code-choices").hidden = true;
  if (!navigator.mediaDevices?.getUserMedia) {
    return setMsg("이 주소에서는 카메라를 쓸 수 없습니다. (https 또는 localhost 주소에서만 동작) 아래 '다른 방법으로 검사'를 이용하세요.");
  }
  try {
    // 해상도를 높게 요청한다(1920×1080). 포스터 전체를 멀리서 비춰도 작은 QR이 읽힐 만큼 화소가 남게 하기 위함.
    // ideal 은 '되면 이만큼'이라는 뜻이라, 지원하지 않는 기기는 가능한 가장 가까운 해상도로 켜진다.
    stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment", width: { ideal: 1920 }, height: { ideal: 1080 } } });
  } catch (e) {
    stream = null;
    if (!auto) setMsg("카메라 권한이 없거나 카메라를 찾을 수 없습니다. 아래 '다른 방법으로 검사'를 이용하세요.");
    return;
  }
  const video = $("video");
  video.srcObject = stream;
  await video.play();
  setZoom(1);
  setCameraUI(true);
  scanning = true;
  requestAnimationFrame(scanLoop);
}

function stopCamera() {
  scanning = false;
  if (stream) stream.getTracks().forEach((t) => t.stop());
  stream = null;
  setCameraUI(false);
}

// QR 읽기 도구 두 가지
//  ① BarcodeDetector: 브라우저에 들어 있는 QR 인식 기능(안드로이드 크롬 등). 작은 QR·기울어진 QR에 강하고 빠르다.
//  ② jsQR: 위 기능이 없는 브라우저(아이폰 사파리 등)에서 쓰는 기존 라이브러리.
let detector = null;
if ("BarcodeDetector" in window) {
  BarcodeDetector.getSupportedFormats()
    .then((f) => { if (f.includes("qr_code")) detector = new BarcodeDetector({ formats: ["qr_code"] }); })
    .catch(() => {});
}
const scanCanvas = document.createElement("canvas");  // QR을 찾을 부분만 그려 두는 보이지 않는 캔버스
const SCAN_GAP_MS = 120;  // 고해상도 화면을 매 프레임 읽으면 기기가 느려지므로 간격을 둔다
let lastScan = 0;

// 지금 화면에 보이는 부분(확대했으면 가운데 1/zoom)에서 QR을 찾아 내용을 돌려준다. 없으면 빈 문자열.
async function readQr(video) {
  const vw = video.videoWidth, vh = video.videoHeight;
  const w = Math.round(vw / zoom), h = Math.round(vh / zoom);
  scanCanvas.width = w;
  scanCanvas.height = h;
  const ctx = scanCanvas.getContext("2d", { willReadFrequently: true });
  ctx.drawImage(video, (vw - w) / 2, (vh - h) / 2, w, h, 0, 0, w, h);
  if (detector) {
    try {
      const found = await detector.detect(scanCanvas);
      return found.length ? found[0].rawValue : "";
    } catch (e) {
      detector = null;  // 내장 기능이 실패하면 이후로는 jsQR 을 쓴다
    }
  }
  const img = ctx.getImageData(0, 0, w, h);
  const code = window.jsQR && jsQR(img.data, w, h, { inversionAttempts: "dontInvert" });
  return (code && code.data) || "";
}

async function scanLoop(now = performance.now()) {
  if (!scanning) return;
  const video = $("video");
  if (video.readyState === video.HAVE_ENOUGH_DATA && now - lastScan >= SCAN_GAP_MS) {
    lastScan = now;
    const text = await readQr(video);
    if (!scanning) return;  // 읽는 동안 카메라가 꺼졌으면 그만둔다
    if (text) {
      // 서버에 올릴 사진은 확대하지 않은 넓은 원본 화면 (안내문이 함께 담기도록)
      const canvas = $("frame");
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      canvas.getContext("2d").drawImage(video, 0, 0);
      onCameraCode(text, canvas);
      return;
    }
  }
  requestAnimationFrame(scanLoop);
}

const isWebUrl = (t) => /^https?:\/\//i.test(t);
const seenNotWeb = new Set();  // 이미 안내한 '웹 주소가 아닌 QR'. 같은 QR을 계속 비추는 동안 사진을 반복해서 올리지 않는다.

// 카메라는 화면에서 QR을 하나만 잡는다. 그 순간의 화면을 서버에 올려 QR을 모두 다시 읽고,
// 2개 이상이면 목록에서 고르게 한다. 올린 화면(안내문 포함)은 맥락 분석에도 쓴다.
async function onCameraCode(text, canvas) {
  scanning = false;
  text = text.trim();
  const resume = () => { scanning = true; setTimeout(() => requestAnimationFrame(scanLoop), 1500); };
  if (!isWebUrl(text) && seenNotWeb.has(text)) return resume();
  let imageId = null;
  let codes = [];
  try {
    const blob = await new Promise((r) => canvas.toBlob(r, "image/jpeg", 0.85));
    const up = await uploadImage(blob, true);
    imageId = up.image_id;
    codes = up.codes;
  } catch (e) {
    imageId = null; // 프레임 저장에 실패해도 분석은 진행
  }
  // 서버가 놓쳤더라도 카메라가 읽은 QR은 목록에 넣는다.
  if (!codes.some((c) => c.text.trim() === text)) codes.unshift({ text, is_url: isWebUrl(text) });
  if (codes.length > 1) {
    stopCamera();
    return showChoices(codes, imageId);
  }
  if (!isWebUrl(text)) {
    seenNotWeb.add(text);
    setMsg(`${NOT_WEB} (QR 내용: ${text})`);
    return resume();
  }
  analyze(text, imageId);
}

// ---------- 결과 화면 ----------
function sourceTag(source) {
  const cls = source === "AI 판단" ? "ai" : source === "DB" ? "db" : "";
  return `<span class="src ${cls}">${esc(source)}</span>`;
}

// ---------- 점검 결과 트리: 대분류(예방 수칙) > 중분류 > 검사 항목 ----------
// 점검 목록 상태 표시: '안전'은 안전을 보장하지 않는다는 원칙에 맞춰 '이상 없음'으로 말한다
const STATUS_LABEL = { danger: "위험", caution: "주의", safe: "이상 없음", unknown: "확인 불가", na: "해당 없음", blank: "-", phase2: "준비 중", info: "참고" };
const CAT_ICONS = {
  globe: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.8 2.5 15.2 0 18M12 3c-2.5 2.8-2.5 15.2 0 18"/></svg>',
  form: '<svg viewBox="0 0 24 24"><rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h5"/></svg>',
  download: '<svg viewBox="0 0 24 24"><path d="M12 4v11m0 0-4-4m4 4 4-4M5 19h14"/></svg>',
  qr: '<svg viewBox="0 0 24 24"><rect x="4" y="4" width="6" height="6" rx="1"/><rect x="14" y="4" width="6" height="6" rx="1"/><rect x="4" y="14" width="6" height="6" rx="1"/><path d="M14 14h2v2h-2zM18 18h2v2h-2zM14 18h2M18 14h2"/></svg>',
  ai: '<svg viewBox="0 0 24 24"><rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 3v3M15 3v3M9 18v3M15 18v3M3 9h3M3 15h3M18 9h3M18 15h3M10 10h4v4h-4z"/></svg>',
  shield: '<svg viewBox="0 0 24 24"><path d="M12 3 5 6v5c0 4.6 3 8.4 7 9.5 4-1.1 7-4.9 7-9.5V6l-7-3Z"/><path d="m9 12 2 2 4-4"/></svg>',
};
let lastResult = null;
const openCats = new Set();
let openCheck = null;
let detailMode = false;  // false: 탐지된 항목만(처음) / true: 전체 점검 항목을 분류별로 ('전체 항목 보기' 체크)
let aiNote = "";         // 'AI 분석' 분류 맨 위에 보여 줄 대표 근거 문장(판정 카드에서 옮겨 온 것)
// 화면에 보여 주는 상태는 위험·주의·이상 없음뿐이다. 확인 불가·해당 없음·'-'·준비 중은 화면에서 뺀다 (12/7 멘토링: 화면 최소화)
const isShown = (s) => s === "danger" || s === "caution" || s === "safe";
const RANK = { danger: 3, caution: 2, safe: 1 };
// 상태가 같을 때 분류를 보여 주는 순서: 중요한 것(피싱 신고 목록이 든 '주소 확인')부터
const CAT_ORDER = ["official_address", "ai_analysis", "personal_info", "app_install", "safe_evidence"];
const catOrder = (c) => { const i = CAT_ORDER.indexOf(c.id); return i < 0 ? CAT_ORDER.length : i; };
const topRank = (checks) => Math.max(0, ...checks.map((k) => RANK[k.status] || 0));
const isIssue = (s) => s === "danger" || s === "caution";
const badge = (s) => `<span class="badge ${s}">${STATUS_LABEL[s]}</span>`;

function checkDetail(c) {
  if (!c.items.length) return `<div class="check-detail"><p>${esc(c.summary)}</p></div>`;
  const rows = c.items.map((i) => {
    const kind = i.tier === "safe" ? "안전 근거" : i.tier === "weak" ? "저위험 근거"
      : i.source === "조합 규칙" ? "복합 위험 근거" : "고위험 근거";
    const pts = i.type === "notice" ? " · 점수와 별개인 주의사항"
      : i.tier === "confirmed" ? " · 점수와 관계없이 위험"
      : i.points ? ` · ${i.tier === "safe" ? "+" : "−"}${i.points}점 (${kind})` : "";  // 화면 점수는 '안전 점수'(100점에서 깎는 방식)
    return `<li><p>${esc(i.detail)}</p><p class="muted small">출처: ${esc(i.source)}${pts}</p></li>`;
  }).join("");
  return `<div class="check-detail"><ul>${rows}</ul></div>`;
}

function renderReport() {
  const d = lastResult;
  const compact = !detailMode;
  // 보여 줄 항목만 남기고 중요도순으로 늘어놓는다: 위험 → 주의 → 이상 없음. 상태가 같으면 CAT_ORDER 순서.
  // 처음(compact)에는 위험·주의 항목만, '전체 항목 보기'에서는 이상 없음까지 보여 준다. 남는 항목이 없는 분류·묶음은 통째로 뺀다.
  const cats = d.report.map((c) => {
    const sections = c.sections.map((s) => ({
      name: s.name,
      checks: s.checks.filter((k) => (compact ? isIssue(k.status) : isShown(k.status))).sort((a, b) => RANK[b.status] - RANK[a.status]),
    })).filter((s) => s.checks.length).sort((a, b) => topRank(b.checks) - topRank(a.checks));
    const top = topRank(sections.flatMap((s) => s.checks));
    // 분류의 상태는 화면에 남은 항목으로 다시 정한다 (숨긴 '확인 불가' 때문에 분류가 '확인 불가'로 보이지 않게)
    const status = c.kind === "safe" ? c.status : top === 3 ? "danger" : top === 2 ? "caution" : "safe";
    return { ...c, sections, top, status };
  }).filter((c) => c.sections.length).sort((a, b) => (b.top - a.top) || (catOrder(a) - catOrder(b)));

  let html = "";
  cats.forEach((c) => {
    const open = openCats.has(c.id);  // 분류는 처음에 모두 접혀 있고, 누른 분류만 펼친다
    // 처음 보기에서는 실제로 보이는 항목 수를, 전체 보기에서는 위험·주의 수를 센다.
    const shown = compact ? c.sections.reduce((n, s) => n + s.checks.length, 0) : c.issues;
    const headInner = `<span class="cat-icon">${CAT_ICONS[c.icon] || ""}</span>
      <span class="cat-name">${esc(c.short)}</span>
      ${shown ? `<span class="cat-count">${shown}건</span>` : ""}
      ${badge(c.status)}`;
    html += `<div class="cat"><button class="cat-head st-${c.status}" data-cat="${c.id}" aria-expanded="${open}">${headInner}<span class="chev">${open ? "▴" : "▾"}</span></button>`;
    if (open) {
      if (c.id === "ai_analysis" && aiNote) html += `<p class="cat-note"><span class="pill">AI</span> ${esc(aiNote)}</p>`;
      c.sections.forEach((s) => {
        const checks = s.checks;
        if (s.name) html += `<p class="sec-name">${esc(s.name)}</p>`;
        checks.forEach((k) => {
          const key = `${c.id}/${k.id}`;
          html += `<button class="check" data-check="${key}" aria-expanded="${openCheck === key}">
            <span class="check-name">${esc(k.name)}</span>${badge(k.status)}</button>`;
          if (openCheck === key) html += checkDetail(k);
        });
      });
    }
    html += `</div>`;
  });
  $("report").innerHTML = html || `<p class="muted small">확인이 필요한 항목은 없어요.</p>`;
  $("report").querySelectorAll("[data-cat]").forEach((b) => b.addEventListener("click", () => {
    const id = b.dataset.cat;
    openCats.has(id) ? openCats.delete(id) : openCats.add(id);
    renderReport();
  }));
  $("report").querySelectorAll("[data-check]").forEach((b) => b.addEventListener("click", () => {
    openCheck = openCheck === b.dataset.check ? null : b.dataset.check;
    renderReport();
  }));
}

$("report-detail").addEventListener("change", (e) => {
  detailMode = e.target.checked;
  renderReport();
});

// ---------- QR 목적 비교 (안내문 사진 vs 실제 페이지) ----------
function renderContext(d) {
  const c = d.context;
  // 비교를 하지 못한 경우(사진 없음·QR만 찍힘·안내문을 읽지 못함)는 칸을 통째로 숨긴다. 스티커 의심만 있으면 그것은 보여 준다
  $("ctx-block").hidden = c.status !== "ok" && !(c.notice && c.notice.sticker);
  if (c.status === "qr_only") {  // 단순 QR: 비교할 안내문이 없으므로 결과를 비워 둔다
    $("ctx-notice").textContent = "-";
    $("ctx-page").textContent = "-";
    $("ctx-result").innerHTML = "";
    $("ctx-text-box").hidden = true;
    return;
  }
  $("ctx-notice").textContent = c.notice_purpose || ({ no_context: "사진 없음" }[c.status] || "읽지 못함");
  $("ctx-page").textContent = c.page_purpose || (d.ai.result ? d.ai.result.page_purpose : "-");
  let html;
  if (c.status === "ok") {
    const ids = c.signals.map((s) => s.id);
    const st = ids.includes("ai_context_mismatch") ? "danger" : ids.includes("ai_context_unclear") ? "caution" : "safe";
    const word = { danger: "목적 불일치", caution: "확인 필요", safe: c.decision === "판단불가" ? "판단 보류" : "목적 일치" }[st];
    html = `<p class="ctx-line"><span class="badge ${st}">${word}</span> ${esc(c.message)}</p>`;
    if (c.p_mismatch !== null) {
      const p = Math.round(c.p_mismatch * 100);
      html += `<div class="ctx-prob"><span class="muted small">불일치 확률</span>
        <span class="bar"><i class="${st}" style="width:${p}%"></i></span><strong>${p}%</strong></div>`;
    }
    html += `<p class="muted small">${sourceTag("AI 판단")} 안내문 읽기 Gemini · 목적 비교 ${esc(c.engine)}${c.reason ? " · " + esc(c.reason) : ""}</p>`;
  } else {
    html = `<p class="muted small">${esc(c.message)}</p>`;
  }
  if (c.notice && c.notice.sticker) {
    html += `<p class="ctx-line"><span class="badge caution">스티커 의심</span> QR이 덧붙인 스티커로 보입니다.</p>`;
  }
  $("ctx-result").innerHTML = html;
  $("ctx-text-box").hidden = !c.notice;
  $("ctx-text").textContent = c.notice ? c.notice.text : "";
}

// ---------- AI 검사 자율 영역: AI가 규칙 결과를 모르는 채로 독립 재검사해 찾은 점 ----------
function renderCross(x) {
  const box = $("cross-box");
  box.hidden = !x || x.status === "skipped";
  if (box.hidden) return;
  $("cross-note").textContent = x.with_notice
    ? "AI가 안내문 사진과 페이지를 함께 보고, 규칙 결과를 모르는 채로 다시 검사했습니다."
    : "AI가 페이지를 보고, 규칙 결과를 모르는 채로 다시 검사했습니다.";
  const sevCls = { 높음: "danger", 중간: "caution", 낮음: "info" };
  let html = "";
  if (x.status !== "ok") {
    html = `<p class="muted small">${esc(x.message)}</p>`;
  } else if (!x.findings.length) {
    html = `<p class="ctx-line"><span class="badge safe">없음</span> AI가 발견한 문제가 없습니다.</p>`;
  } else {
    html = x.findings.map((f) => `<div class="cross-item">
        <p class="ctx-line"><span class="badge ${sevCls[f.severity] || "info"}">${esc(f.severity)}</span>
          <span class="badge info">${esc(f.perspective)}</span> ${esc(f.message || f.description)}</p>
        ${f.message && f.description ? `<p class="small muted"><span class="k">AI 설명</span> ${esc(f.description)}</p>` : ""}
        ${f.notice_evidence ? `<p class="small"><span class="k">안내문</span> “${esc(f.notice_evidence)}”</p>` : ""}
        ${f.page_evidence ? `<p class="small"><span class="k">페이지</span> “${esc(f.page_evidence)}”</p>` : ""}
      </div>`).join("");
    html += `<p class="muted small">${x.signal ? `AI 추가 점검 감점 ${x.signal.points}점 (최대 ${x.max_points}점)` : "점수 없음"}</p>`;
  }
  if (x.dropped) html += `<p class="muted small">근거 문장을 원문에서 찾지 못한 ${x.dropped}건은 제외했습니다.</p>`;
  if (x.lowered) html += `<p class="muted small">확인되는 사실이 부족한 ${x.lowered}건은 등급을 한 단계 낮췄습니다.</p>`;
  $("cross-body").innerHTML = html;
}

// ---------- 화면 문구: 해요체로 바꿔 보여 주기 (서버 문구·테스트는 그대로 두고 화면에서만 바꾼다) ----------
// 맨 위 제목은 한 단어 키워드(안전·경고·위험)로 보여 준다.
// 이 도구는 안전을 보장할 수 없으므로, '안전'일 때는 바로 아래 줄에 '의심 신호를 찾지 못했다'는 뜻임을 밝힌다.
// 점수가 경고 기준에 가까운 단계(check)는 '안전' 대신 '확인 권장'으로 말한다.
const SAFE_TITLE = { none: "안전", minor: "안전", check: "확인 권장" };
const VERDICT_TITLE = { danger: "위험", caution: "경고" };

// 제목 바로 아래 한 줄: ① 예외 상황(점수와 관계없이 판정을 바꾼 사유, 검사를 못 한 경우)이 있으면 그것을,
// ② 없으면 문제를 짧게 요약한 문장을 보여 준다.
const SAFE_SUMMARY = { none: "의심 신호를 찾지 못했어요.", minor: "참고할 점이 조금 있어요.", check: "의심되는 점이 있어 확인이 필요해요." };
function summaryLine(d) {
  const kind = d.headline && d.headline.kind;
  const reasons = d.risk_reasons || [];
  const failures = d.failures || [];
  // 킬 스위치는 판정 카드의 빨간 안내 상자(renderKill)가 사유를 말하므로, 이 줄에는 할 일만 적는다.
  if ((d.kill_switches || []).length) return friendlyLine(d.action);
  // ① 예외 상황
  // 킬 스위치(tier=confirmed)는 세 가지: 피싱 신고 목록 등재, 안내문과 페이지 목적 강한 불일치(12/1), 공식 주소 대조로 확인한 사칭(12/4)
  if (reasons.some((r) => r.id === "phishing_db")) return "피싱 신고 목록에 등록된 주소예요. 점수와 관계없이 위험으로 판정했어요.";
  if (reasons.some((r) => r.id === "ai_context_mismatch")) return "안내문과 실제 페이지의 목적이 달라요. 점수와 관계없이 위험으로 판정했어요.";
  if (reasons.some((r) => r.id === "ai_official_mismatch")) return "잘 알려진 서비스를 흉내 냈지만 공식 주소가 아니에요. 점수와 관계없이 위험으로 판정했어요.";
  if (kind === "피싱 + 악성코드" || kind === "악성코드") return "악성 소프트웨어를 퍼뜨리는 사이트로 등록돼 있어요.";
  if (kind === "앱 설치") return "앱 설치 파일을 내려받는 링크예요.";
  if (failures.some((f) => f.startsWith("페이지에 접속하지 못해"))) {
    return d.verdict === "safe" ? "페이지에 접속하지 못해 주소만 검사했어요. 안전한지 판단할 수 없어요."
      : "페이지에 접속하지 못해 주소만 검사했어요.";
  }
  // 하지 못한 검사가 있으면 무엇을 못 했는지 말한다 (항목 목록에서는 '확인 불가'를 숨기므로 여기서만 알 수 있다)
  if (d.verdict === "safe" && failures.length) {
    const first = failures[0].replace(/\s*\(.*\)\s*$/, "");  // 괄호 안 자세한 사유는 '자세히 보기'에서
    return `${first}${failures.length > 1 ? ` (외 ${failures.length - 1}가지)` : ""}. 결과가 정확하지 않을 수 있어요.`;
  }
  // ② 문제 요약
  if (d.verdict === "safe") return SAFE_SUMMARY[d.safe_level] || "";
  return AI_NOTE[d.one_liner] || friendlyLine(d.one_liner);
}

// 서버 문장 → 짧은 문장 (판정 아래 요약 줄에 쓴다). 모르는 문장이면 해요체로만 바꿔 쓴다.
const AI_NOTE = {
  "AI 분석에서 의심스러운 점이 발견되었습니다.": "AI 분석에서 의심스러운 점을 찾았어요.",
  "유명 서비스를 내세우지만 운영 주체의 사이트가 아닙니다.": "유명 서비스를 내세우지만 공식 사이트가 아니에요.",
  "QR 안내문의 목적과 실제 페이지의 목적이 다릅니다.": "안내문과 실제 페이지의 목적이 달라요.",
  "QR 안내문과 실제 페이지의 내용이 서로 어긋납니다.": "안내문과 페이지 내용이 서로 달라요.",
  "QR코드가 원래 인쇄된 것이 아니라 덧붙인 스티커로 보입니다.": "덧붙인 스티커 QR로 보여요.",
};

// 페이지에 접속하지 못했는데 위험 신호도 없는 경우: 본 것이 주소뿐이라 '안전'이라고 할 수 없다 → '확인 불가'
const fetchFailed = (d) => (d.failures || []).some((f) => f.startsWith("페이지에 접속하지 못해"));
const isUnknown = (d) => d.verdict === "safe" && fetchFailed(d);
function friendlyTitle(d) {
  if (isUnknown(d)) return "확인 불가";
  if (d.verdict === "safe") return SAFE_TITLE[d.safe_level] || d.summary;
  return VERDICT_TITLE[d.verdict] || d.summary;  // 모르는 판정이면 서버 원문을 그대로 쓴다
}

// 문장 단위로 정확히 아는 것은 통째로 바꾸고, 나머지는 문장 끝(~습니다)만 해요체로 바꾼다.
const LINE_EXACT = [
  ["피싱 정황이 발견되지 않았습니다.", "피싱으로 의심되는 정황을 찾지 못했어요."],
  ["피싱 근거는 없고, 참고할 점만 일부 있습니다.", "피싱 근거는 없고, 참고할 점만 조금 있어요."],
  ["피싱 근거는 부족하지만 의심되는 점이 있습니다.", "피싱 근거는 부족하지만 의심되는 점이 있어요."],
  ["다만 피싱과 별개로 확인이 필요한 점이", "다만 따로 확인이 필요한 점이"],
];
const LINE_ENDINGS = [
  ["주소입니다", "주소예요"], ["아닙니다", "아니에요"], ["다릅니다", "달라요"], ["어긋납니다", "어긋나요"],
  ["보입니다", "보여요"], ["연결됩니다", "연결돼요"], ["입력받습니다", "입력받아요"], ["발견되었습니다", "발견됐어요"],
  ["았습니다", "았어요"], ["었습니다", "었어요"], ["있습니다", "있어요"], ["없습니다", "없어요"], ["높습니다", "높아요"],
  ["입니다", "이에요"], ["습니다", "어요"],
];
function friendlyLine(text) {
  let s = String(text || "");
  LINE_EXACT.forEach(([a, b]) => { s = s.split(a).join(b); });
  LINE_ENDINGS.forEach(([a, b]) => { s = s.split(a).join(b); });
  return s;
}

// 킬 스위치 안내 상자: 점수와 관계없이 '위험'으로 판정한 사유를 판정 카드 안에 띄운다.
// 첫 화면 글자를 줄이려고 항목 이름만 굵게 보여 주고(세부 설명·제목 줄은 뺌), 아래에 설명 한 줄만 둔다. 이때 점수·막대는 숨긴다.
// 화면에 보여 주는 점수는 '안전 점수' = 100 − 위험 점수 (12/7 멘토링: 안전할수록 높은 점수).
// 서버·설정·검증 스크립트의 점수(높을수록 위험)와 판정 기준은 그대로이고, 화면 표시만 뒤집는다.
const safeScore = (d) => d.risk_display.max - d.risk_display.value;
function renderKill(d) {
  const ks = d.kill_switches || [];
  const box = $("kill-box");
  box.hidden = !ks.length;
  if (!ks.length) return (box.innerHTML = "");
  box.innerHTML = `${ks.map((k) => `<div class="kill-item"><strong>${esc(k.title)}</strong></div>`).join("")}
    <p class="kill-foot">점수와 관계없이 위험으로 판정했어요.</p>`;
}

function renderResult(d) {
  // 첫 화면: 판정(색상) + 안전 점수(100점 만점) + 대표 예방 수칙 한 줄 + 행동 안내
  const unknown = isUnknown(d);
  $("verdict").className = unknown ? "verdict unknown" : `verdict ${d.verdict}${d.safe_level ? " lvl-" + d.safe_level : ""}`;
  // pathLength="1": 아이콘 선이 그려지는 효과(CSS)가 모양에 상관없이 같은 길이로 동작하게 한다
  $("verdict-icon").innerHTML = ICONS[unknown ? "unknown" : d.verdict].split("<path ").join('<path pathLength="1" ').split("<circle ").join('<circle pathLength="1" ');
  $("verdict-label").textContent = friendlyTitle(d);  // 한 단어 키워드 (서버 원문은 d.summary)
  // 판정 아래에는 예외 상황이나 문제 요약 한 줄을 둔다. 같은 문장이 두 번 나오지 않게 'AI 분석' 분류 안의 안내(aiNote)는 비운다.
  aiNote = "";
  const line = summaryLine(d);
  $("one-liner").textContent = line;
  $("one-liner").hidden = !line;
  renderKill(d);
  // 안전 점수(100점 만점) + 막대. 막대는 왼쪽이 위험(빨강), 오른쪽이 안전(초록)이고 글자 없이 색으로만 구분한다
  // 점수로 정한 판정이 아닐 때는 점수·막대를 숨긴다: 킬 스위치(점수와 관계없이 위험), 확인 불가(접속 실패로 본 것이 없음)
  const rd = d.risk_display;
  const score = safeScore(d);
  const killed = (d.kill_switches || []).length > 0;
  $("risk").hidden = killed || unknown;
  countUp($("risk-value"), score);
  $("risk-fill").style.setProperty("--w", `${score}%`);  // 점의 위치. CSS 애니메이션이 0에서 이 값까지 옮긴다
  // 구간 색(위험·경고·안전)이 바뀌는 지점. 서버 기준(위험 점수)을 안전 점수 자리로 뒤집어 넣는다
  $("risk-bar").style.setProperty("--t1", `${rd.max - rd.danger}%`);
  $("risk-bar").style.setProperty("--t2", `${rd.max - rd.caution}%`);
  // (판정 카드의 '일부 검사를 하지 못했어요' 안내는 뺐다. 검사하지 못한 항목은 화면에 나오지 않는다)
  $("more").open = false;

  // 점검 결과 트리: 분류(대메뉴)는 처음에 모두 접혀 있다. 처음엔 문제가 있는 분류만, '전체 항목 보기'를 체크하면 모든 분류가 나온다.
  lastResult = d;
  openCats.clear();
  openCheck = null;
  detailMode = false;
  $("report-detail").checked = false;
  renderReport();

  $("r-input").textContent = d.input_url;
  $("r-final").textContent = d.final_url;
  $("r-final-row").hidden = d.final_url === d.input_url;
  renderContext(d);

  // AI 분석. AI 검사를 아예 하지 않은 경우(신뢰 사이트·피싱 DB 등재로 생략 등)는 칸을 통째로 숨긴다. 실패한 경우는 사유를 보여 준다
  const ai = d.ai;
  $("ai-block").hidden = ai.status === "skipped" && (!d.cross_check || d.cross_check.status === "skipped");
  let html = "";
  if (ai.status === "ok" && ai.result) {
    const r = ai.result;
    html = `<div class="kv">
      <div><span class="k">페이지 목적</span><span class="v">${esc(r.page_purpose)}</span></div>
      <div><span class="k">표방 서비스</span><span class="v">${esc(r.claimed_service || "없음")}</span></div>
      <div><span class="k">요구 정보</span><span class="v">${esc(r.requested_info.join(", ") || "없음")}</span></div>
      <div><span class="k">판단</span><span class="v">${sourceTag("AI 판단")}${esc(ai.message)}</span></div>
      <div><span class="k">근거</span><span class="v muted">${esc(r.reason)}</span></div></div>`;
  } else if (ai.status === "error") {
    html = `<p>AI 분석 불가 <span class="muted small">(${esc(ai.message)}) · 규칙 기반 결과로 판정했습니다.</span></p>`;
  } else {
    html = `<p class="muted">${esc(ai.message)}</p>`;
  }
  if (d.screenshot) html += `<img class="thumb" src="${esc(d.screenshot)}" alt="접속 페이지 미리보기">`;
  $("ai-body").innerHTML = html;
  $("ai-agree").textContent = d.ai_agreement ? d.ai_agreement.label : "";
  renderCross(d.cross_check);

  // 점수·검사 정보 (점수는 상세보기에서만 표시)
  const b = d.breakdown;
  const ck = d.checks;
  $("detail-body").innerHTML = `<div class="kv">
    <div><span class="k">안전 점수</span><span class="v">${score}점 (판정 기준: 안전 ${rd.max - b.thresholds.caution + 1}점 이상, 위험 ${rd.max - b.thresholds.danger}점 이하 / 100점 만점)${killed ? " · 점수와 관계없이 위험 판정" : ""}</span></div>
    <div><span class="k">점수 구성</span><span class="v">100점에서 고위험 근거 −${b.strong}점, 저위험 근거 −${b.weak}점 (합계 ${b.weak_raw}점, 반영 상한 ${b.weak_cap}점), AI 검사 −${b.ai}점 (합계 ${b.ai_raw}점, 반영 상한 ${b.ai_cap}점), 안전 근거 +${b.safe}점</span></div>
    <div><span class="k">접속 결과</span><span class="v">${esc(ck.fetch)}</span></div>
    <div><span class="k">사이트가 만들어진 날</span><span class="v">${esc(ck.domain_created)}</span></div>
    <div><span class="k">인증서</span><span class="v">${esc(ck.cert)}</span></div>
    <div><span class="k">Safe Browsing</span><span class="v">${esc(ck.safe_browsing)}</span></div>
    <div><span class="k">OpenPhish</span><span class="v">${esc(ck.phish_feed)}</span></div>
    <div><span class="k">AI 모델</span><span class="v">${esc(ai.model || "-")}</span></div>
  </div>
  <h3>리다이렉트 경로</h3>
  <ol class="chain mono small">${d.redirects.map((h) => `<li>${esc(h.url)} <span class="muted">(${h.status})</span></li>`).join("")}</ol>`;
}

// ---------- 페이지로 이동 (리다이렉트) ----------
// 안전(확인 권장 포함): 5초 뒤 자동 이동(취소 가능). 경고·위험·검사 일부 실패: '이동' 버튼을 눌러야만 이동.
// 자동 이동은 같은 탭에서 한다(버튼을 누르지 않고 새 탭을 열면 브라우저가 팝업으로 막는다). 버튼 이동은 새 탭으로 연다.
const SAVE_KEY = "qr-last-result";  // 마지막 결과 보관: 페이지에 다녀와도 첫 화면이 아니라 결과 화면이 나오게 한다
const AUTO_GO_SECONDS = 5;  // 판정 결과를 읽을 시간을 준다
let goTimer = null;

// 이동할 주소: QR에 담긴 원래 주소(없으면 최종 도착 주소). http/https 가 아니면 이동하지 않는다.
function goUrl(d) {
  for (const u of [d.input_url, d.final_url]) {
    try { if (/^https?:$/.test(new URL(u).protocol)) return u; } catch (e) { /* 주소 형식이 아니면 다음 후보 */ }
  }
  return null;
}
// 자동 이동 조건: 안전 판정(확인 권장 단계 포함)이고, 하지 못한 검사가 하나도 없을 때만
const canAutoGo = (d) => d.verdict === "safe" && !(d.failures || []).length;

function saveResult(d) {
  // sessionStorage: 탭을 닫으면 지워지는 브라우저 임시 저장소. 용량이 넘치면 미리보기 사진을 빼고 다시 넣는다.
  try { sessionStorage.setItem(SAVE_KEY, JSON.stringify(d)); }
  catch (e) {
    try { sessionStorage.setItem(SAVE_KEY, JSON.stringify({ ...d, screenshot: null })); } catch (e2) { /* 저장 못 해도 화면은 그대로 동작 */ }
  }
}
function loadSaved() {
  try { return JSON.parse(sessionStorage.getItem(SAVE_KEY)); } catch (e) { return null; }
}
function clearSaved() {
  try { sessionStorage.removeItem(SAVE_KEY); } catch (e) { /* 무시 */ }
}

function cancelAutoGo() {
  clearInterval(goTimer);
  goTimer = null;
  $("go-note").hidden = true;
  document.body.classList.remove("counting");
}
function startAutoGo(url) {
  let left = AUTO_GO_SECONDS;
  const tick = () => ($("go-count").textContent = `${left}초 뒤 페이지로 이동해요`);
  tick();
  $("go-note").hidden = false;
  document.body.classList.add("counting");
  goTimer = setInterval(() => {
    left -= 1;
    if (left > 0) return tick();
    cancelAutoGo();
    location.href = url;
  }, 1000);
}
// 결과에 맞춰 하단 버튼을 정한다. auto: 방금 분석한 결과일 때만 true (다녀와서 다시 그릴 때는 자동 이동하지 않는다)
function setupGo(d, { auto }) {
  cancelAutoGo();
  const url = goUrl(d);
  const safe = canAutoGo(d);
  $("go").hidden = !url;
  $("go").textContent = d.verdict === "danger" ? "위험 페이지 이동" : "페이지 이동";  // 버튼 문구는 명사형
  // 안전이면 '이동'을, 그 밖에는 '다른 QR 검사'를 눈에 띄는 버튼으로 둔다.
  $("go").className = `btn ${safe ? "primary" : "ghost"}`;
  $("again").className = `btn ${safe && url ? "ghost" : "primary"}`;
  if (url && safe && auto) startAutoGo(url);
}

$("go-cancel").addEventListener("click", cancelAutoGo);
$("go").addEventListener("click", () => {
  const url = lastResult && goUrl(lastResult);
  if (!url) return;
  cancelAutoGo();
  if (lastResult.verdict === "danger") return setGoModal(true, url);  // 위험: 앱 안 확인창을 한 번 거친다
  openPage(url);
});

// 새 탭으로 연다. noopener: 열린 페이지가 이 화면을 조작하지 못하게 한다
const openPage = (url) => window.open(url, "_blank", "noopener,noreferrer");

// 위험 페이지 이동 확인창 (앱 안 팝업). 기본 선택은 '이동하지 않기'이고, 바깥을 누르거나 Esc 를 눌러도 닫힌다.
// 결과 화면의 동그란 X 아이콘과 겹치지 않게, 확인창은 세모 경고 표지를 쓴다.
const WARN_ICON = '<svg viewBox="0 0 24 24"><path d="M12 3.5 2.5 20h19L12 3.5Z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/><path d="M12 10v4.5" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/><circle cx="12" cy="17.2" r="1.2" fill="currentColor"/></svg>';
let goModalUrl = null;
function setGoModal(open, url = null) {
  goModalUrl = open ? url : null;
  if (open) {
    $("go-modal-icon").innerHTML = WARN_ICON;
    $("go-modal-url").textContent = url;
  }
  $("go-modal").hidden = !open;
  (open ? $("go-modal-no") : $("go")).focus();
}
$("go-modal-no").addEventListener("click", () => setGoModal(false));
$("go-modal-yes").addEventListener("click", () => {
  const url = goModalUrl;
  setGoModal(false);
  if (url) openPage(url);
});
$("go-modal").addEventListener("click", (e) => { if (e.target === e.currentTarget) setGoModal(false); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("go-modal").hidden) setGoModal(false); });

// 왼쪽 위 앱 아이콘: 홈(첫 화면)으로 간다. 보관한 결과를 지우지 않으면 새로 열린 화면이 결과 화면을 다시 그린다.
document.querySelector(".brand").addEventListener("click", clearSaved);

$("again").addEventListener("click", () => {
  cancelAutoGo();
  clearSaved();
  show("input-view");
  setMsg("");
  $("url-input").value = "";
  $("alt").open = false;
  window.scrollTo({ top: 0 });
  startCamera({ auto: true });
});

// 예방 수칙 목록을 설정 파일 문구로 채운다. (실패하면 HTML의 기본 문구 유지)
fetch("/api/rules").then((r) => r.json()).then((d) => {
  $("tips-list").innerHTML = d.principles.map((t) => `<li>${esc(t)}</li>`).join("");
}).catch(() => {});

// 시작: 보관해 둔 결과가 있으면(페이지에 다녀온 경우) 결과 화면을 다시 보여 주고, 없으면 첫 화면에서 바로 카메라를 켠다.
setCameraUI(false);
(function start() {
  const saved = loadSaved();
  if (saved) {
    try {
      renderResult(saved);
      show("result-view");
      setupGo(saved, { auto: false });
      return;
    } catch (e) {
      clearSaved();  // 보관한 결과가 깨졌으면 버리고 첫 화면으로
      show("input-view");
    }
  }
  startCamera({ auto: true });
})();
