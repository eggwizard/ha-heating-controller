/* Heating Controller – optional Lovelace card, no external dependencies. */
const TEXT = {
  en: {
    title: "Heating", current: "Current temperature", target: "Target",
    normal: "Normal", cyclic: "Cyclic", period: "Cycle period",
    on_minutes: "Heating time", timer_minutes: "Timer duration",
    timer: "Shutdown timer", remaining: "Time remaining", ends: "Ends",
    next: "Next transition", off: "Off", heating_window: "Heating window",
    resting: "Resting", manual: "Manual / unmanaged", stopping: "Stopping",
    unavailable: "Source unavailable", matched: "Source state matched",
    waiting_confirmation: "Confirming source state", checking_override: "Checking source mode conflict", external_override: "External control",
    heat_failed_stopped: "Stopped after failed heating request", invalid_saved_state: "Invalid saved state",
    target_outside_source_range: "Target outside source range", reconcile_error: "Controller error",
    heat_not_confirmed: "Heating not confirmed", not_confirmed: "State not confirmed",
    command_failed: "Command failed", source: "Source", source_heat: "Heat", source_off: "Off",
    details: "Details", decrease: "Decrease target", increase: "Increase target",
    power_on: "Start heating", power_off: "Stop heating", pending: "Sending request…",
    missing: "Choose a Heating Controller climate entity.", incomplete: "Some controls are unavailable.",
    timer_hint: "Changing duration affects the next timer only.",
    timer_start: "Enable shutdown timer", timer_stop: "Cancel timer only",
    invalid: "Enter a value within the allowed range.", error: "Request failed",
    entity: "Virtual heating controller", no_entities: "No Heating Controller entities found.",
  },
  ko: {
    title: "난방", current: "현재 온도", target: "목표 온도",
    normal: "일반 난방", cyclic: "주기난방", period: "반복 주기",
    on_minutes: "난방 허용 시간", timer_minutes: "타이머 시간",
    timer: "종료 타이머", remaining: "남은 시간", ends: "종료 예정",
    next: "다음 전환까지", off: "꺼짐", heating_window: "난방 허용 구간",
    resting: "휴지 중", manual: "수동 / 제어 해제", stopping: "정지 처리 중",
    unavailable: "원본 연결 불가", matched: "제어 상태 일치",
    waiting_confirmation: "원본 상태 확인 중", checking_override: "원본 상태 불일치 확인 중", external_override: "외부 제어 감지",
    heat_failed_stopped: "난방 요청 실패로 정지", invalid_saved_state: "저장 상태 오류",
    target_outside_source_range: "지원 온도 범위 초과", reconcile_error: "제어기 오류",
    heat_not_confirmed: "난방 확인 실패", not_confirmed: "상태 확인 실패",
    command_failed: "명령 실패", source: "원본", source_heat: "난방 모드", source_off: "꺼짐",
    details: "상세 상태", decrease: "목표 온도 낮추기", increase: "목표 온도 높이기",
    power_on: "난방 시작", power_off: "난방 정지", pending: "요청 전송 중…",
    missing: "Heating Controller 가상 난방 엔터티를 선택하세요.", incomplete: "일부 제어 항목을 사용할 수 없습니다.",
    timer_hint: "시간 변경은 다음 타이머부터 적용됩니다.",
    timer_start: "종료 타이머 시작", timer_stop: "타이머만 취소",
    invalid: "허용 범위 안의 값을 입력하세요.", error: "요청 실패",
    entity: "가상 난방 제어기", no_entities: "등록된 가상 난방 제어기가 없습니다.",
  },
};
const words = (hass) => TEXT[(hass?.locale?.language || hass?.language || "en").startsWith("ko") ? "ko" : "en"];
const finite = (value) => value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value));
const usable = (state) => !!state && !["unknown", "unavailable"].includes(state.state);
// An unpressed HA button legitimately has an unknown timestamp.
const pressable = (state) => !!state && state.state !== "unavailable";
const domains = {
  period: "number", on_minutes: "number", timer_minutes: "number", timer: "switch",
  phase: "sensor", status: "sensor", phase_remaining: "sensor", timer_remaining: "sensor",
  timer_end: "sensor", stop: "button",
};
const isController = (state) => !!state?.entity_id?.startsWith("climate.") &&
  !!state.attributes?.controller_entities && typeof state.attributes.controller_entities === "object";
const climateChoices = (hass) => Object.values(hass?.states || {}).filter(isController);
const getNumber = (state) => usable(state) && finite(state.state) ? Number(state.state) : null;
function minutes(state) {
  const n = getNumber(state);
  if (n === null) return null;
  const unit = state.attributes?.unit_of_measurement;
  if (unit === "s") return n / 60;
  if (unit === "h") return n * 60;
  if (unit === "d") return n * 1440;
  return n;
}
const numberText = (value, hass) => finite(value)
  ? new Intl.NumberFormat(hass?.locale?.language || hass?.language || "en", {maximumFractionDigits: 2}).format(Number(value)) : "—";
const durationText = (state, hass) => getNumber(state) === null ? "—"
  : numberText(state.state, hass) + " " + (state.attributes?.unit_of_measurement || "min");
function deadlineText(state, hass) {
  if (!usable(state) || !Number.isFinite(Date.parse(state.state))) return "—";
  const options = {month: "short", day: "numeric", hour: "numeric", minute: "2-digit"};
  if (hass?.config?.time_zone) options.timeZone = hass.config.time_zone;
  try { return new Intl.DateTimeFormat(hass?.locale?.language || hass?.language || "en", options).format(new Date(state.state)); }
  catch { return new Date(state.state).toLocaleString(); }
}

class HeatingControllerCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({mode: "open"});
    this._busy = false;
    this._error = "";
    this.shadowRoot.innerHTML = `
      <style>
        :host { display:block; color:var(--primary-text-color,#222); --hc-accent:#e8842d; }
        ha-card { display:block; padding:18px; box-sizing:border-box; }
        * { box-sizing:border-box; }
        .head,.row { display:flex; align-items:center; gap:12px; }
        .head { min-width:0; }
        .head img { width:44px; height:44px; object-fit:contain; flex:none; }
        .fallback { width:44px; height:44px; font-size:26px; text-align:center; color:var(--secondary-text-color,#777); }
        .headtext { flex:1; min-width:0; }
        .name { font-size:1.05rem; font-weight:650; overflow-wrap:anywhere; }
        .small,.sub { color:var(--secondary-text-color,#777); font-size:.82rem; }
        .sub { margin-top:4px; line-height:1.35; }
        button,input { font:inherit; color:inherit; }
        button { cursor:pointer; background:var(--secondary-background-color,#f1f1f1); border:1px solid var(--divider-color,#9995); border-radius:12px; min-height:42px; padding:8px 12px; }
        button:disabled,input:disabled { opacity:.5; cursor:default; }
        button:focus-visible,input:focus-visible { outline:2px solid var(--primary-color,#03a9f4); outline-offset:2px; }
        .power { flex:none; min-width:48px; font-size:23px; padding:6px; border-radius:14px; }
        .power[aria-pressed=true] { background:var(--hc-accent); color:#151515; border-color:transparent; }
        .temperature { display:flex; flex-wrap:wrap; justify-content:space-between; gap:16px; padding:20px 0 16px; }
        .temp { font-size:2.05rem; font-weight:650; font-variant-numeric:tabular-nums; white-space:nowrap; line-height:1.25; }
        .target-row { display:flex; align-items:center; gap:8px; }
        .target-row button { width:38px; min-height:38px; padding:2px; font-size:22px; }
        .target-row .temp { font-size:1.6rem; }
        .modes { display:grid; grid-template-columns:1fr 1fr; gap:5px; padding:4px; border-radius:14px; background:var(--secondary-background-color,#eeeeee); }
        .modes button { border:0; background:transparent; min-height:38px; }
        .modes button[aria-pressed=true] { color:var(--hc-accent); background:var(--card-background-color,#fff); box-shadow:0 1px 3px #0002; font-weight:650; }
        .settings { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:12px; margin:14px 0 10px; }
        .field { display:grid; gap:4px; min-width:0; }
        .fieldbox { display:flex; align-items:center; background:var(--secondary-background-color,#eee); border:1px solid var(--divider-color,#9994); border-radius:10px; padding:3px 7px; gap:4px; }
        .fieldbox input { width:100%; min-width:0; background:transparent; border:0; border-radius:4px; font-size:1.1rem; min-height:34px; font-weight:600; }
        .unit { font-size:.78rem; color:var(--secondary-text-color,#777); }
        .bar { height:8px; display:flex; gap:3px; border-radius:5px; overflow:hidden; background:var(--divider-color,#9994); margin-top:12px; }
        .bar span { background:var(--hc-accent); border-radius:5px; }
        .phaseleft { margin-top:8px; }
        .timer { border-top:1px solid var(--divider-color,#9994); padding-top:15px; margin-top:17px; }
        .timer .row { justify-content:space-between; }
        .timer .field { margin-top:12px; }
        .toggle { min-width:54px; min-height:36px; border-radius:22px; padding:4px 10px; }
        .toggle[aria-pressed=true] { background:var(--hc-accent); color:#151515; border-color:transparent; font-weight:650; }
        .deadline { margin-top:10px; display:grid; gap:4px; font-size:.9rem; }
        .deadline .row { gap:8px; flex-wrap:wrap; }
        .notice { color:var(--error-color,#c34739); margin-top:12px; font-size:.86rem; overflow-wrap:anywhere; }
        details { margin-top:14px; border-top:1px solid var(--divider-color,#9994); padding-top:9px; }
        summary { cursor:pointer; color:var(--secondary-text-color,#777); font-size:.85rem; padding:6px 0; }
        details .small { line-height:1.6; overflow-wrap:anywhere; }
        [hidden] { display:none!important; }
        @media (max-width:330px) { ha-card {padding:13px;} .temperature { gap:10px; } .temp {font-size:1.7rem;} .target-row {gap:5px;} }
      </style>
      <ha-card>
        <div class="head">
          <img id="picture" alt="" hidden><span id="fallback" class="fallback" aria-hidden="true">♨</span>
          <div class="headtext"><div class="name" id="name"></div><div id="phase" class="sub"></div></div>
          <button id="power" class="power" type="button" aria-pressed="false">⏻</button>
        </div>
        <div class="temperature">
          <div><div class="small" data-label="current"></div><div id="current" class="temp">—</div></div>
          <div><div class="small" data-label="target"></div><div class="target-row">
            <button id="minus" type="button">−</button><div id="target" class="temp">—</div><button id="plus" type="button">+</button>
          </div></div>
        </div>
        <div class="modes"><button id="normal" type="button" data-label="normal"></button><button id="cyclic" type="button" data-label="cyclic"></button></div>
        <div id="cycles">
          <div class="settings">
            <label class="field"><span class="small" data-label="period"></span><span class="fieldbox"><input id="period" type="number" inputmode="decimal"><span class="unit" id="period-unit"></span></span></label>
            <label class="field"><span class="small" data-label="on_minutes"></span><span class="fieldbox"><input id="on_minutes" type="number" inputmode="decimal"><span class="unit" id="on_minutes-unit"></span></span></label>
          </div>
          <div id="bar" class="bar" role="img"><span id="onbar"></span></div>
          <div class="small phaseleft" id="phaseleft"></div>
        </div>
        <section class="timer">
          <div class="row"><strong data-label="timer"></strong><button class="toggle" id="timer" type="button" aria-pressed="false">OFF</button></div>
          <label class="field"><span class="small" data-label="timer_minutes"></span><span class="fieldbox"><input id="timer_minutes" type="number" inputmode="decimal"><span class="unit" id="timer_minutes-unit"></span></span></label>
          <div class="small" id="timerhint" data-label="timer_hint" hidden></div>
          <div class="deadline" id="timerinfo" hidden>
            <div class="row"><span class="small" data-label="remaining"></span><strong id="timerleft"></strong></div>
            <div class="row"><span class="small" data-label="ends"></span><span id="end"></span></div>
          </div>
        </section>
        <div class="notice" id="notice" role="status" hidden></div>
        <details><summary data-label="details"></summary><div class="small" id="status"></div><div class="small" id="source"></div></details>
      </ha-card>`;
    this.$("power").addEventListener("click", () => this._power());
    this.$("minus").addEventListener("click", () => this._temperature(-1));
    this.$("plus").addEventListener("click", () => this._temperature(1));
    for (const mode of ["normal", "cyclic"]) this.$(mode).addEventListener("click", () => this._preset(mode));
    for (const key of ["period", "on_minutes", "timer_minutes"]) {
      this.$(key).addEventListener("change", () => this._number(key));
      this.$(key).addEventListener("blur", () => this._render());
    }
    this.$("timer").addEventListener("click", () => this._timer());
  }
  $(id) { return this.shadowRoot.getElementById(id); }
  setConfig(config) {
    if (!config || typeof config.entity !== "string" || !config.entity.startsWith("climate.")) throw new Error("Choose a virtual Heating Controller climate entity");
    this._config = {...config};
    this._error = "";
    this._render();
  }
  set hass(hass) { this._hass = hass; this._render(); }
  set preview(value) { this._preview = Boolean(value); this._render(); }
  get preview() { return this._preview; }
  getCardSize() { return 7; }
  getGridOptions() { return {columns: 12, rows: "auto", min_columns: 6}; }
  static getConfigElement() { return document.createElement("heating-controller-card-editor"); }
  static getStubConfig(hass) { return {entity: climateChoices(hass)[0]?.entity_id || ""}; }
  get _climate() { return this._hass?.states?.[this._config?.entity]; }
  _related(key) {
    if (!isController(this._climate)) return null;
    const id = this._climate.attributes.controller_entities[key];
    return typeof id === "string" && id.startsWith(domains[key] + ".") ? this._hass.states[id] : null;
  }
  _render() {
    if (!this._config || !this._hass) return;
    const hass = this._hass, w = words(hass), c = this._climate, valid = isController(c);
    const a = c?.attributes || {}, live = valid && ["off", "heat"].includes(c.state);
    const active = live && c.state === "heat", enabled = !this._busy && !this.preview;
    const phase = this._related("phase")?.state, status = this._related("status")?.state || a.controller_status;
    const stopping = phase === "stopping";
    const timer = this._related("timer"), timerOn = timer?.state === "on";
    for (const el of this.shadowRoot.querySelectorAll("[data-label]")) el.textContent = w[el.dataset.label] || el.dataset.label;
    this.$("name").textContent = this._config.name || (valid ? a.friendly_name || c.entity_id : w.title);
    this.$("phase").textContent = !valid ? w.missing : !live ? w.unavailable : stopping ? w.stopping
      : active ? w[phase] || w.manual : w.off;
    const url = a.entity_picture, picture = this.$("picture");
    // Only load bundled same-origin heating icons.
    const known = live && typeof url === "string" && /^\/heating_controller\/state_icons\/[\w.\-]+\/(off|heat|cycle_heat|cycle_rest)\.png$/.test(url);
    picture.hidden = !known; if (known && picture.getAttribute("src") !== url) picture.src = url;
    this.$("fallback").hidden = known;
    const power = this.$("power");
    power.setAttribute("aria-pressed", String(active));
    power.title = active || stopping || !live ? w.power_off : w.power_on;
    power.setAttribute("aria-label", power.title);
    power.disabled = !enabled || !valid || stopping || (!live && !pressable(this._related("stop")));
    const unit = a.temperature_unit || hass.config?.unit_system?.temperature || "°C";
    this.$("current").textContent = live && finite(a.current_temperature) ? numberText(a.current_temperature,hass) + unit : "—";
    this.$("target").textContent = live && finite(a.temperature) ? numberText(a.temperature,hass) + unit : "—";
    for (const [id,label] of [["minus","decrease"],["plus","increase"]]) {
      const b = this.$(id); b.title = w[label]; b.setAttribute("aria-label",w[label]);
      b.disabled = !enabled || !live || !finite(a.temperature) ||
        (id === "minus" && Number(a.temperature) <= Number(a.min_temp)) ||
        (id === "plus" && Number(a.temperature) >= Number(a.max_temp));
    }
    for (const mode of ["normal","cyclic"]) {
      const b = this.$(mode); b.disabled = !enabled || !live;
      b.setAttribute("aria-pressed",String(a.preset_mode === mode));
    }
    this.$("cycles").hidden = a.preset_mode !== "cyclic";
    for (const key of ["period","on_minutes","timer_minutes"]) {
      const state = this._related(key), input = this.$(key), attrs = state?.attributes || {};
      input.disabled = !enabled || !usable(state);
      for (const key of ["min","max","step"]) {
        if (finite(attrs[key])) input.setAttribute(key, String(attrs[key])); else input.removeAttribute(key);
      }
      if (this.shadowRoot.activeElement !== input || input.disabled) input.value = getNumber(state) ?? "";
      this.$(key+"-unit").textContent = attrs.unit_of_measurement || "";
    }
    const period = minutes(this._related("period")), on = minutes(this._related("on_minutes"));
    const ratio = period > 0 && on !== null ? Math.min(100,Math.max(0,100*on/period)) : 0;
    this.$("onbar").style.width = ratio + "%";
    this.$("bar").setAttribute("aria-label", w.on_minutes + ": " + Math.round(ratio) + "%");
    this.$("phaseleft").textContent = w.next + ": " + durationText(this._related("phase_remaining"),hass);
    const toggle = this.$("timer"); toggle.textContent = timerOn ? "ON" : "OFF";
    toggle.setAttribute("aria-pressed",String(timerOn));
    toggle.title = timerOn ? w.timer_stop : w.timer_start; toggle.setAttribute("aria-label",toggle.title);
    toggle.disabled = !enabled || !usable(timer) || (!timerOn && !live);
    this.$("timerinfo").hidden = !timerOn; this.$("timerhint").hidden = !timerOn;
    this.$("timerleft").textContent = durationText(this._related("timer_remaining"),hass);
    this.$("end").textContent = deadlineText(this._related("timer_end"),hass);
    this.$("status").textContent = w[a.command_error || status] || a.command_error || status || "—";
    this.$("source").textContent = w.source + ": " + (a.source_hvac_mode === "heat" ? w.source_heat : a.source_hvac_mode === "off" ? w.source_off : w.unavailable);
    const warning = a.command_error || (["unavailable","checking_override","external_override","heat_failed_stopped","command_failed","not_confirmed"].includes(status) ? status : "");
    const missing = valid && ["period","on_minutes","timer_minutes","timer"].some(key=>!this._related(key));
    const notice = this._error || (this._busy ? w.pending : "") || (!valid ? w.missing : "") || (warning ? w[warning] || warning : "") || (missing ? w.incomplete : "");
    this.$("notice").textContent = notice; this.$("notice").hidden = !notice;
  }
  async _call(domain, service, entity, data={}) {
    if (this._busy || this.preview || !entity || !isController(this._climate)) return;
    this._busy = true; this._error = ""; this._render();
    try {
      await this._hass.callService(domain,service,{entity_id:entity,...data});
    } catch (err) {
      this._error = words(this._hass).error + ": " + (err?.message || String(err));
    } finally { this._busy = false; this._render(); }
  }
  _power() {
    const c = this._climate;
    if (!isController(c) || this.$("power").disabled) return;
    if (c.state === "off" || c.state === "heat") return this._call("climate","set_hvac_mode",c.entity_id,{hvac_mode:c.state === "heat" ? "off" : "heat"});
    const stop = this._related("stop"); if (pressable(stop)) return this._call("button","press",stop.entity_id);
  }
  _temperature(delta) {
    const c = this._climate, a = c?.attributes || {};
    if (this.$(delta < 0 ? "minus" : "plus").disabled || !finite(a.temperature)) return;
    const step = finite(a.target_temp_step) && Number(a.target_temp_step)>0 ? Number(a.target_temp_step) : 1;
    const min = finite(a.min_temp) ? Number(a.min_temp) : -Infinity, max = finite(a.max_temp) ? Number(a.max_temp) : Infinity;
    const temperature = Math.round(Math.min(max,Math.max(min,Number(a.temperature)+delta*step))*1e6)/1e6;
    return this._call("climate","set_temperature",c.entity_id,{temperature});
  }
  _preset(mode) {
    if (this.$(mode).disabled || this._climate?.attributes?.preset_mode === mode) return;
    return this._call("climate","set_preset_mode",this._climate.entity_id,{preset_mode:mode});
  }
  _number(key) {
    const state = this._related(key), input = this.$(key), value = input.valueAsNumber;
    if (input.disabled || !usable(state)) return;
    if (!Number.isFinite(value) || !input.checkValidity()) {
      this._error = words(this._hass).invalid; input.value = getNumber(state) ?? ""; this._render(); return;
    }
    if (value !== getNumber(state)) return this._call("number","set_value",state.entity_id,{value});
  }
  _timer() {
    const state=this._related("timer");
    if (this.$("timer").disabled || !usable(state)) return;
    return this._call("switch",state.state === "on" ? "turn_off" : "turn_on",state.entity_id);
  }
}

class HeatingControllerCardEditor extends HTMLElement {
  constructor() {
    super(); this.attachShadow({mode:"open"});
    this.shadowRoot.innerHTML = `<style>:host{display:block;padding:12px 0}label{display:grid;gap:8px}select{font:inherit;max-width:100%;padding:10px;border-radius:8px;color:var(--primary-text-color);background:var(--card-background-color);border:1px solid var(--divider-color)}small{display:block;margin-top:8px;color:var(--secondary-text-color)}</style><label><span></span><select></select></label><small></small>`;
    this._select=this.shadowRoot.querySelector("select");
    this._select.addEventListener("change", () => {
      this._config={...this._config,entity:this._select.value};
      this.dispatchEvent(new CustomEvent("config-changed",{detail:{config:this._config},bubbles:true,composed:true}));
    });
  }
  setConfig(config) { this._config={...config}; this._render(); }
  set hass(hass) { this._hass=hass; this._render(); }
  _render() {
    if (!this._hass || !this._config) return;
    const w=words(this._hass), choices=climateChoices(this._hass);
    this.shadowRoot.querySelector("label span").textContent=w.entity;
    this.shadowRoot.querySelector("small").textContent=choices.length?"":w.no_entities;
    const signature=JSON.stringify([this._config.entity,choices.map(s=>[s.entity_id,s.attributes.friendly_name])]);
    if (signature===this._signature) return; this._signature=signature;
    this._select.replaceChildren(new Option("—",""));
    for (const state of choices) this._select.add(new Option(state.attributes.friendly_name || state.entity_id,state.entity_id));
    if (this._config.entity && !choices.some(s=>s.entity_id===this._config.entity)) this._select.add(new Option(this._config.entity,this._config.entity));
    this._select.value=this._config.entity || "";
  }
}
if (!customElements.get("heating-controller-card")) customElements.define("heating-controller-card",HeatingControllerCard);
if (!customElements.get("heating-controller-card-editor")) customElements.define("heating-controller-card-editor",HeatingControllerCardEditor);
window.customCards ??= [];
if (!window.customCards.some(c => c.type === "heating-controller-card")) window.customCards.push({
  type:"heating-controller-card",name:"Heating Controller",description:"Cyclic heating and shutdown timer",preview:true,
});
