// The panel in the sidebar: alerts, suggestions and settings.

import { h } from "./dom.js";
import { afterTime, loadLanguage, longTime, shortTime, translator } from "./i18n.js";
import { icon } from "./icons.js";
import "./screen.js"; // Also for a page that was open before the integration was added.
import {
  allowNavigate,
  allowPopups,
  deviceName,
  isOnly,
  mayNavigate,
  mayShowPopups,
  screenId,
  setOnly,
} from "./local.js";
import { STYLE } from "./style.js";

const NAMESPACE = "zapny_talk_to_me";
const GROUPS = ["doors", "safety", "lights", "air", "weather", "people", "care"];
const CHIPS = 6;
const POPUP_TIMES = [15, 30, 60, 120, 300, 600, 1800, 0];
const OWN_PATH = "own";
const copy = (value) => JSON.parse(JSON.stringify(value));

class TalkPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.tab = "alerts";
    this.data = null; // what the integration sent
    this.draft = null; // the alert being edited
    this.sentences = [];
    this.dirty = false;
    this.views = [];
    this.room = "";
    this.expanded = new Set();
    this.only = { available: isOnly("available"), active: isOnly("active") };
    this.t = translator("en");
    this.head = h("header");
    this.nav = h("nav", { role: "tablist" });
    this.main = h("main");
    this.toastBox = h("div", { "aria-live": "polite" });
    this.dialog = h("dialog");
    this.shadowRoot.append(h("style", {}, STYLE), this.head, this.nav, this.main, this.toastBox, this.dialog);
  }

  // -- Home Assistant gives us these ----------------------------------------

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    this.toggleAttribute("dark", Boolean(hass.themes?.darkMode));
    if (first) this.speak(hass.locale?.language || hass.language);
    if (first && this.isConnected) this.start();
  }

  // One language for everything: the panel, the sentences and the names.
  async speak(language) {
    if (this.wanted === language) return;
    this.wanted = language;
    // Saved alerts may be in other languages.
    const others = new Set((this.data?.alerts || []).map((alert) => alert.language).filter(Boolean));
    await Promise.all([language, ...others].map(loadLanguage));
    if (this.wanted !== language) return;
    this.t = translator(language);
    this.lang = this.t.language;
    this.render();
  }

  get hass() {
    return this._hass;
  }

  set narrow(narrow) {
    if (this._narrow === narrow) return;
    this._narrow = narrow;
    this.toggleAttribute("narrow", Boolean(narrow));
    this.render();
  }

  set panel(panel) {
    this.static = panel.config.static;
    this.renderHead();
  }

  connectedCallback() {
    if (this._hass) this.start();
  }

  start() {
    this.reconnect ??= () => this.connect();
    this._hass.connection.removeEventListener("ready", this.reconnect);
    this._hass.connection.addEventListener("ready", this.reconnect);
    this.connect();
  }

  disconnectedCallback() {
    this._hass?.connection.removeEventListener("ready", this.reconnect);
    clearTimeout(this.retry);
    this.stop();
    window.zapnyTalkToMeEditing = false;
  }

  // -- talking to the integration -------------------------------------------

  send(command, data = {}) {
    return this._hass.callWS({ type: `${NAMESPACE}/${command}`, ...data });
  }

  stop() {
    // After a lost connection there is nothing to end, and the answer is an error.
    Promise.resolve(this.unsubscribe?.()).catch(() => {});
    this.unsubscribe = null;
  }

  async connect() {
    clearTimeout(this.retry);
    this.stop();
    try {
      this.data = await this.send("get");
      this.wanted = null;
      await this.speak(this.data.language);
      const unsubscribe = await this._hass.connection.subscribeMessage((message) => this.update(message), {
        type: `${NAMESPACE}/subscribe`,
      }, { resubscribe: false });
      if (!this.isConnected) {
        unsubscribe();
        return;
      }
      this.unsubscribe = unsubscribe;
      this.failed = false;
      this.render();
      this.loadViews();
    } catch {
      this.failed = true;
      this.render();
      this.retry = setTimeout(() => this.connect(), 5000);
    }
  }

  update(message) {
    if (!message) {
      this.retry = setTimeout(() => this.connect(), 2000);
      return;
    }
    const screens = JSON.stringify(this.data.screens);
    const days = JSON.stringify(this.data.days);
    Object.assign(this.data, message);
    this.speak(this.data.language);
    const moved = screens !== JSON.stringify(this.data.screens);
    const daysMoved = days !== JSON.stringify(this.data.days);
    if (this.draft?.id) {
      const saved = this.alert(this.draft.id);
      if (!saved) this.close();
      else {
        this.draft.enabled = saved.enabled;
        if (!this.dirty) this.draft = copy(saved);
      }
    }
    // Do not take the field away from somebody who is typing.
    const field = this.shadowRoot.activeElement;
    const typing = field?.matches("select, input:not([type=checkbox]):not([type=radio])");
    if (this.tab === "alerts") this.renderSide();
    if (((moved || daysMoved) && !typing && this.tab !== "ideas") || (daysMoved && this.tab === "settings")) this.renderMain();
    else if (this.tab === "ideas") this.renderMain();
    this.renderHead();
    this.renderTabs();
  }

  async loadViews() {
    const views = [];
    const add = async (title, base, url_path) => {
      let list = [];
      try {
        const config = await this._hass.callWS({ type: "lovelace/config", url_path, force: false });
        list = (config.views || []).filter((view) => !view.subview || view.path);
      } catch {
        // A generated dashboard does not list its views.
      }
      if (!list.length) views.push({ path: base, title });
      list.forEach((view, index) => {
        const name = view.title || view.path || String(index + 1);
        views.push({ path: `${base}/${view.path || index}`, title: `${title} / ${name}` });
      });
    };
    let boards = [];
    try {
      boards = await this._hass.callWS({ type: "lovelace/dashboards/list" });
    } catch {
      // The user can still type an address.
    }
    const panels = this._hass.panels || {};
    if (panels.lovelace) {
      await add(this._hass.localize?.("panel.states") || "Home Assistant", "/lovelace", null);
    }
    for (const board of boards) {
      if (board.url_path !== "lovelace") await add(board.title, `/${board.url_path}`, board.url_path);
    }
    this.views = views;
    this.renderMain();
  }

  rules(alert) {
    return this.data.templates.find((item) => item.id === alert.template);
  }

  devices(template) {
    const { match, other } = this.data.devices[template];
    return [...match, ...other];
  }

  alert(id) {
    return this.data?.alerts.find((alert) => alert.id === id);
  }

  async attempt(action, done) {
    try {
      const result = await action();
      if (done) this.toast(this.t(done));
      return result ?? true;
    } catch (error) {
      const key = `error_${error?.code}`;
      this.toast(this.t(this.t(key) ? key : "error"), true);
      return null;
    }
  }

  toast(text, bad = false) {
    clearTimeout(this.toastTimer);
    this.toastBox.replaceChildren(h("div", { class: bad ? "toast bad" : "toast" }, text));
    this.toastTimer = setTimeout(() => this.toastBox.replaceChildren(), bad ? 6000 : 3000);
  }

  ask(question, yes) {
    return new Promise((resolve) => {
      const finish = (answer) => {
        this.dialog.close();
        resolve(answer);
      };
      this.dialog.oncancel = () => resolve(false);
      this.dialog.setAttribute("aria-label", question);
      this.dialog.replaceChildren(
        h("p", {}, question),
        h(
          "div",
          { class: "actions" },
          h("button", { class: "button", onclick: () => finish(false) }, this.t("cancel")),
          h("button", { class: "button danger", onclick: () => finish(true) }, yes),
        ),
      );
      this.dialog.showModal();
    });
  }

  // -- opening and changing alerts ------------------------------------------

  async leave() {
    if (this.dirty && !(await this.ask(this.t("discard_ask"), this.t("discard_yes")))) return false;
    this.close();
    return true;
  }

  close() {
    this.draft = null;
    this.setDirty(false);
    this.sentences = [];
    this.proposals = {};
    this.deviceOrder = null;
    this.expanded.delete("devices");
    this.expanded.delete("names");
  }

  setDirty(dirty) {
    this.dirty = dirty;
    window.zapnyTalkToMeEditing = dirty;
    const mark = this.shadowRoot.querySelector(".unsaved");
    if (mark) mark.hidden = !dirty;
  }

  async open(alert) {
    if (this.draft?.id === alert.id && !this._narrow) return;
    if (!(await this.leave())) return;
    this.draft = copy(alert);
    this.ownPath = false;
    this.tab = "alerts";
    this.render();
    this.main.scrollTop = 0;
    if (!this.data.is_admin) return;
    try {
      const { sentences, names } = await this.send("suggest", {
        template: alert.template,
        entity_id: alert.entity_id,
        name: alert.names[alert.entity_id] || "",
      });
      if (this.draft?.id !== alert.id) return;
      this.sentences = sentences;
      this.proposals = names;
      this.renderMain();
    } catch {
      // Only the ready-made sentences are missing.
    }
  }

  async create(template, entityId, only = null) {
    if (!(await this.leave())) return;
    const suggestion = await this.attempt(() => this.send("suggest", { template, entity_id: entityId }));
    if (!suggestion) return;
    this.draft = suggestion.alert;
    delete this.draft.id;
    // Only what is shown for the chosen room.
    if (only) this.draft.others = only.filter((id) => id !== entityId);
    if (!this.data.options.speakers.length) this.draft.mode = "silent";
    else if (!this.data.voice) this.draft.mode = "sound";
    this.sentences = suggestion.sentences;
    this.proposals = suggestion.names;
    this.ownPath = false;
    this.tab = "alerts";
    this.render();
    this.setDirty(true);
    this.main.scrollTop = 0;
  }

  async changeDevice(entityId) {
    const draft = this.draft;
    const index = this.sentences.indexOf(draft.sentence);
    this.change({ entity_id: entityId }, false);
    const suggestion = await this.attempt(() => this.send("suggest", { template: draft.template, entity_id: entityId }));
    if (!suggestion || this.draft !== draft) return;
    this.sentences = suggestion.sentences;
    // Keep a sentence the user wrote; a ready-made one gets the new name.
    if (index >= 0) Object.assign(draft, { sentence: suggestion.sentences[index], language: suggestion.alert.language });
    this.renderMain();
  }

  // How the home says a device. A new alert starts with the suggested name.
  nameOf(id) {
    const { draft } = this;
    const proposal = this.proposals?.[id];
    return draft.names[id] || (draft.id ? proposal?.own : proposal?.name) || proposal?.own || this.original(id);
  }

  original(id) {
    return this.devices(this.draft.template).find((device) => device.entity_id === id)?.name || id;
  }

  async rename(id, value) {
    const draft = this.draft;
    const name = value.trim() || this.proposals?.[id]?.own || this.original(id);
    this.change({ names: { ...draft.names, [id]: name } });
    if (this.rules(draft).many) return;
    const index = this.sentences.indexOf(draft.sentence);
    const suggestion = await this.attempt(() =>
      this.send("suggest", { template: draft.template, entity_id: id, name }),
    );
    if (!suggestion || this.draft !== draft) return;
    this.sentences = suggestion.sentences;
    if (index >= 0) Object.assign(draft, { sentence: suggestion.sentences[index], language: suggestion.alert.language });
    this.renderMain();
  }

  change(values, redraw = true) {
    Object.assign(this.draft, values);
    this.setDirty(true);
    if (redraw) this.renderMain();
    else this.renderExample();
  }

  clean() {
    const alert = copy(this.draft);
    delete alert.active;
    if (alert.mode === "silent") alert.speakers = [];
    alert.names = {};
    for (const id of [alert.entity_id, ...alert.others]) {
      const name = this.nameOf(id);
      // The name from Home Assistant may change, so it is not written down.
      if (name !== (this.proposals?.[id]?.own || this.original(id))) alert.names[id] = name;
    }
    return alert;
  }

  async save() {
    const saved = await this.attempt(() => this.send("save_alert", { alert: this.clean() }));
    if (!saved) return;
    this.draft = copy(saved);
    this.setDirty(false);
    this.toast(this.t("saved"));
    this.render();
    if (!saved.enabled) this.main.scrollTop = 0;
  }

  async remove() {
    const { id, name } = this.draft;
    if (!(await this.ask(this.t("delete_ask", { name }), this.t("delete_yes")))) return;
    if (await this.attempt(() => this.send("delete_alert", { alert_id: id }))) {
      this.close();
      this.render();
    }
  }

  tryIt(onlySpeakers = false) {
    const saved = !this.dirty && this.draft.id && !onlySpeakers;
    return this.attempt(
      () =>
        saved
          ? this.send("test", { alert_id: this.draft.id })
          : this.send("preview", { alert: this.clean(), only_speakers: onlySpeakers }),
      "trying",
    );
  }

  async setEnabled(id, enabled, control) {
    if (!(await this.attempt(() => this.send("set_enabled", { alert_id: id, enabled }))) && control) {
      control.checked = !enabled;
    }
  }

  async saveSettings(changes) {
    this.data.settings = { ...this.data.settings, ...changes };
    await this.attempt(() => this.send("save_settings", { settings: this.data.settings }), "saved");
  }

  // -- drawing ---------------------------------------------------------------

  render() {
    if (!this._hass) return;
    this.renderHead();
    this.renderTabs();
    this.renderMain();
  }

  renderHead() {
    if (!this._hass) return;
    const { t, data } = this;
    const quiet = data?.settings.quiet;
    this.head.replaceChildren(
      this._narrow
        ? h(
            "button",
            {
              class: "button icon",
              "aria-label": t("menu"),
              onclick: () =>
                this.dispatchEvent(new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true })),
            },
            icon("menu"),
          )
        : "",
      h(
        "div",
        { class: "brand" },
        this.static && h("img", { src: `${this.static}/brand/icon.png`, alt: "" }),
        h(
          "div",
          {},
          h("h1", {}, "Zapny Talk to Me"),
          quiet && h("p", { class: "muted small" }, quiet.enabled ? t("quiet_line", quiet) : t("quiet_line_off")),
        ),
      ),
      data && !this.failed
        ? h(
            "label",
            { class: "master" },
            t("all_alerts"),
            this.toggle(t("all_alerts"), data.settings.enabled, (on, control) => this.setEnabled(null, on, control)),
          )
        : "",
    );
  }

  renderTabs() {
    const tabs = [["alerts", this.data?.alerts.length], ...(this.data?.is_admin ? [["ideas"]] : []), ["settings"]];
    this.nav.replaceChildren(
      ...tabs.map(([name, count]) =>
        h(
          "button",
          {
            role: "tab",
            "aria-selected": String(this.tab === name),
            onclick: async () => {
              if (this.tab === name && !(this._narrow && this.draft)) return;
              if (!(await this.leave())) return;
              if (name === "ideas") await this.refresh();
              this.tab = name;
              this.render();
              this.main.scrollTop = 0;
            },
          },
          this.t(`tab_${name}`) + (count ? ` (${count})` : ""),
        ),
      ),
    );
  }

  async refresh() {
    try {
      this.data = await this.send("get");
    } catch {
      // What is on the screen is still good enough.
    }
  }

  renderMain() {
    if (!this._hass) return;
    const top = this.main.scrollTop;
    const focused = this.shadowRoot.activeElement?.id;
    this.main.replaceChildren(this.content());
    this.main.scrollTop = top;
    if (focused) this.shadowRoot.getElementById(focused)?.focus();
  }

  content() {
    if (this.failed) return h("p", { class: "card empty" }, this.t("not_ready"));
    if (!this.data) return h("p", { class: "muted" }, this.t("loading"));
    if (this.tab === "ideas") return this.ideas();
    if (this.tab === "settings") return this.settings();
    return this.alerts();
  }

  toggle(label, on, change, disabled = false) {
    return h(
      "span",
      { class: "toggle" },
      h("input", {
        type: "checkbox",
        role: "switch",
        class: "switch",
        "aria-label": label,
        checked: on,
        disabled,
        onchange: (event) => change(event.target.checked, event.target),
      }),
    );
  }

  field(label, control, wide = false) {
    control.id = control.id || `field-${label}`;
    return h("div", { class: wide ? "field wide" : "field" }, h("label", { for: control.id }, label), control);
  }

  select(options, value, change) {
    return h(
      "select",
      { value: String(value), onchange: (event) => change(event.target.value) },
      options.map(([key, text]) => h("option", { value: String(key) }, text)),
    );
  }

  number(value, min, max, step, change) {
    return h("input", {
      type: "number",
      inputmode: "decimal",
      min,
      max,
      step,
      value,
      onchange: (event) => {
        const number = Number(event.target.value);
        const good = event.target.value !== "" && Number.isFinite(number);
        const result = good ? Math.min(max, Math.max(min, number)) : value;
        event.target.value = result;
        change(result);
      },
    });
  }

  time(value, change) {
    return h("input", {
      type: "time",
      value,
      onchange: (event) => {
        if (event.target.value) change(event.target.value.slice(0, 5));
        else event.target.value = value;
      },
    });
  }

  // -- the list ---------------------------------------------------------------

  alerts() {
    const { t, data } = this;
    if (!data.alerts.length && !this.draft) {
      return h(
        "div",
        { class: "card empty" },
        h("h2", {}, t("empty_title")),
        h("p", { class: "muted" }, data.is_admin ? t("empty_text") : t("only_admin")),
        data.is_admin &&
          h("button", { class: "button primary", onclick: () => this.nav.children[1].click() }, t("empty_button")),
      );
    }
    this.side = h("div", { class: "side" });
    this.renderSide();
    return h(
      "div",
      { class: this.draft ? "split open" : "split" },
      this.side,
      h("div", { class: "detail" }, this.draft ? this.editor() : h("p", { class: "card empty muted" }, t("pick"))),
    );
  }

  renderSide() {
    if (!this.side || !this.data) return;
    const { t, data } = this;
    this.side.replaceChildren(
      ...[
        !data.settings.enabled && h("p", { class: "note" }, t("all_off")),
        !data.is_admin && h("p", { class: "note" }, t("only_admin")),
        h(
          "div",
          { class: "card list" },
          data.alerts.map((alert) => this.item(alert)),
          data.is_admin &&
            h(
              "div",
              { class: "pad" },
              h("button", { class: "button wide", onclick: () => this.nav.children[1].click() }, t("add")),
            ),
        ),
      ].filter(Boolean),
    );
  }

  item(alert) {
    const current = this.draft?.id === alert.id;
    return h(
      "div",
      { class: `item${current ? " current" : ""}${alert.enabled ? " on" : ""}` },
      h(
        "button",
        { onclick: () => this.open(alert), "aria-current": current && "true" },
        icon(this.rules(alert).icon),
        h(
          "span",
          {},
          h("b", {}, alert.name),
          h(
            "span",
            { class: "muted small" },
            alert.active && h("span", { class: "live" }, `${this.t("now")}. `),
            this.summary(alert),
          ),
        ),
      ),
      this.toggle(alert.name, alert.enabled, (on, control) => this.setEnabled(alert.id, on, control)),
    );
  }

  summary(alert) {
    const { t } = this;
    let line = this.timing(alert);
    if (alert.quiet === "speak" && this.data.settings.quiet.enabled) line += `, ${t("night_line")}`;
    if (!alert.skip_days.length) return line;
    const days = alert.skip_days.map((kind) => t(`days_${kind}`).toLowerCase()).join(", ");
    return `${line}, ${t("days_line", { days })}`;
  }

  timing(alert) {
    const { t } = this;
    let how = t(`how_${alert.mode}`, { sound: t(`sound_${alert.sound}`) });
    if (alert.mobile.enabled) how = t("how_phone", { how });
    const { kind } = this.rules(alert);
    if (["tomorrow", "today", "check"].includes(kind)) return t("line_at", { how, time: alert.at });
    if (kind === "moment" || kind === "finished") return how;
    return alert.delay ? t("line_after", { how, time: afterTime(t, alert.delay) }) : t("line_now", { how });
  }

  // -- the editor -------------------------------------------------------------

  editor() {
    const { t, draft } = this;
    const back =
      this._narrow &&
      h(
        "button",
        {
          class: "button icon",
          "aria-label": t("back"),
          onclick: async () => (await this.leave()) && this.render(),
        },
        icon("back"),
      );
    if (!this.data.is_admin) {
      return h(
        "div",
        { class: "card" },
        h(
          "div",
          { class: "head" },
          back,
          h("h2", {}, draft.name),
          h("button", { class: "button", onclick: () => this.tryIt() }, t("try")),
        ),
        h("section", {}, h("p", {}, this.example()), h("p", { class: "muted" }, this.summary(draft))),
      );
    }
    return h(
      "div",
      {},
      draft.id &&
        !draft.enabled &&
        !this.dirty &&
        h(
          "div",
          { class: "note" },
          h("span", {}, t("saved_off")),
          h(
            "button",
            {
              class: "button primary",
              onclick: async () => {
                await this.setEnabled(draft.id, true);
                this.renderMain();
              },
            },
            t("turn_on"),
          ),
        ),
      h(
        "div",
        { class: "card" },
        h(
          "div",
          { class: "head" },
          back,
          h("h2", {}, draft.name, " ", h("span", { class: "muted small unsaved", hidden: !this.dirty }, t("unsaved"))),
          h(
            "div",
            { class: "actions" },
            h("button", { class: "button", id: "try", onclick: () => this.tryIt() }, t("try")),
            h("button", { class: "button primary", id: "save", onclick: () => this.save() }, t("save")),
          ),
        ),
        this.partWhen(),
        this.partNames(),
        this.partHow(),
        this.partSentence(),
        this.partSpeakers(),
        this.partView(),
        this.partPhone(),
        draft.id &&
          h(
            "section",
            {},
            h("div", {}, h("button", { class: "button danger", onclick: () => this.remove() }, t("delete"))),
          ),
      ),
    );
  }

  devicePicker(rules) {
    const { t, draft } = this;
    const { match, other } = this.data.devices[draft.template];
    const name = (device) => (device.area ? `${device.name} (${device.area})` : device.name);
    const all = this.devices(draft.template);
    if (!rules.many) {
      const options = (devices) => devices.map((item) => h("option", { value: item.entity_id }, name(item)));
      const known = all.some((device) => device.entity_id === draft.entity_id);
      return this.field(
        t(draft.template === "waste" ? "calendar" : "device"),
        h(
          "select",
          { value: draft.entity_id, onchange: (event) => this.changeDevice(event.target.value) },
          !known && h("option", { value: draft.entity_id }, t("device_gone", { id: draft.entity_id })),
          match.length > 0 && h("optgroup", { label: t("device_match") }, options(match)),
          other.length > 0 && h("optgroup", { label: t("device_other") }, options(other)),
        ),
        true,
      );
    }
    const chosen = [draft.entity_id, ...draft.others];
    const rank = (device) => (chosen.includes(device.entity_id) ? 0 : 1);
    this.deviceOrder ??= [...all].sort((x, y) => rank(x) - rank(y)).map((device) => device.entity_id);
    const list = this.deviceOrder.map((id) => all.find((device) => device.entity_id === id)).filter(Boolean);
    for (const id of chosen) {
      if (!list.some((device) => device.entity_id === id)) {
        list.unshift({ entity_id: id, name: t("device_gone", { id }), area: "" });
      }
    }
    const open = this.expanded.has("devices");
    const shown = open ? list : list.slice(0, Math.max(CHIPS, chosen.length > 12 ? CHIPS : chosen.length));
    return h(
      "div",
      { class: "field wide", role: "group", "aria-label": t("devices", { count: chosen.length }) },
      h("span", { class: "label" }, t("devices", { count: chosen.length })),
      h(
        "div",
        { class: "choices" },
        shown.map((device) => {
          const on = chosen.includes(device.entity_id);
          return h(
            "div",
            { class: on ? "choice on" : "choice" },
            h(
              "label",
              {},
              h("input", {
                type: "checkbox",
                id: `device-${device.entity_id}`,
                checked: on,
                // At least one has to stay.
                disabled: on && chosen.length === 1,
                onchange: (event) => {
                  const next = event.target.checked
                    ? [...chosen, device.entity_id]
                    : chosen.filter((id) => id !== device.entity_id);
                  this.change({ entity_id: next[0], others: next.slice(1) });
                },
              }),
              h("span", {}, h("b", {}, device.name), device.area && h("span", { class: "muted small" }, device.area)),
            ),
          );
        }),
      ),
      shown.length < list.length &&
        h(
          "button",
          {
            class: "button more",
            onclick: () => {
              this.expanded.add("devices");
              this.renderMain();
            },
          },
          t("show_more", { count: list.length - shown.length }),
        ),
    );
  }

  // Names are shown before they are used, above all the translated ones.
  partNames() {
    const { t, draft } = this;
    const rules = this.rules(draft);
    if (!rules.named) return null;
    const chosen = [draft.entity_id, ...draft.others];
    const shown = this.expanded.has("names") ? chosen : chosen.slice(0, CHIPS);
    const translated = !draft.id && chosen.some((id) => this.proposals?.[id]?.translated && !draft.names[id]);
    return h(
      "section",
      {},
      h("h3", {}, t("names")),
      h("p", { class: "muted" }, t("names_text"), translated && ` ${t("names_check")}`),
      h(
        "div",
        { class: "choices" },
        shown.map((id) => {
          const proposal = this.proposals?.[id];
          const own = proposal?.own || this.original(id);
          const input = h("input", {
            id: `name-${id}`,
            value: this.nameOf(id),
            maxlength: 80,
            onchange: (event) => this.rename(id, event.target.value),
          });
          const offer = proposal?.translated && this.nameOf(id) === own;
          return h(
            "div",
            {},
            this.field(own, input),
            offer &&
              h("button", { class: "chip", onclick: () => this.rename(id, proposal.name) }, t("names_use", { name: proposal.name })),
          );
        }),
      ),
      shown.length < chosen.length &&
        h(
          "button",
          {
            class: "button more",
            onclick: () => {
              this.expanded.add("names");
              this.renderMain();
            },
          },
          t("show_more", { count: chosen.length - shown.length }),
        ),
    );
  }

  unit() {
    const device = this.devices(this.draft.template).find((item) => item.entity_id === this.draft.entity_id);
    return device?.unit || (this.draft.template === "battery" ? "%" : "");
  }

  // "6 January: Epiphany", or a whole break.
  comingDays(kind) {
    const { next } = this.data.days[kind];
    if (!next) return "";
    const show = (day) =>
      new Intl.DateTimeFormat(this.t.language, { day: "numeric", month: "numeric", timeZone: "UTC" }).format(
        new Date(`${day}T00:00:00Z`),
      );
    const when = next.to === next.from ? show(next.from) : `${show(next.from)} – ${show(next.to)}`;
    return next.name ? `${when}, ${next.name}` : when;
  }

  daysProblem(kind) {
    const { problem } = this.data.days[kind];
    return problem ? this.t(`days_${problem}`) : "";
  }

  // Days when the alert stays silent.
  partDays() {
    const { t, draft } = this;
    if (!this.rules(draft).days) return null;
    const skipped = draft.skip_days;
    const problems = ["holiday", "school"].filter((kind) => skipped.includes(kind) && this.data.days[kind].problem);
    return h(
      "div",
      { class: "field wide", role: "group", "aria-label": t("days") },
      h("span", { class: "label" }, t("days")),
      h(
        "div",
        { class: "choices" },
        ["weekend", "holiday", "school"].map((kind) => {
          const on = skipped.includes(kind);
          const about = kind === "weekend" ? t("days_weekend_text") : this.comingDays(kind);
          return h(
            "div",
            { class: on ? "choice on" : "choice" },
            h(
              "label",
              {},
              h("input", {
                type: "checkbox",
                id: `skip-${kind}`,
                checked: on,
                onchange: (event) =>
                  this.change({
                    skip_days: event.target.checked ? [...skipped, kind] : skipped.filter((item) => item !== kind),
                  }),
              }),
              h("span", {}, h("b", {}, t(`days_${kind}`)), about && h("span", { class: "muted small" }, about)),
            ),
          );
        }),
      ),
      problems.map((kind) => h("p", { class: "warn" }, `${t(`days_${kind}`)}: ${this.daysProblem(kind)}`)),
      problems.length > 0 && h("p", { class: "muted small" }, t("days_where")),
    );
  }

  setDays() {
    const { t, data } = this;
    const { days } = data.settings;
    const save = (changes) => this.saveSettings({ days: { ...this.data.settings.days, ...changes } });
    const names = {
      of: (code) => {
        try {
          return new Intl.DisplayNames([t.language], { type: "region" }).of(code);
        } catch {
          return code; // An old browser shows the codes.
        }
      },
    };
    const countries = data.days.countries
      .map((code) => [code, names.of(code)])
      .sort((x, y) => x[1].localeCompare(y[1], t.language));
    const own = data.days.country && !days.country ? ` (${names.of(data.days.country)})` : "";
    const source = (kind) =>
      this.field(
        t(`days_${kind}`),
        this.select(
          [["", t("days_known")], ...data.options.calendar.map((item) => [item.entity_id, item.name])],
          days[`${kind}_calendar`],
          (value) => save({ [`${kind}_calendar`]: value }),
        ),
      );
    const state = (kind) => {
      const coming = this.comingDays(kind);
      const problem = this.daysProblem(kind);
      return [
        coming && h("p", { class: "muted" }, t(`days_next_${kind}`, { when: coming })),
        problem && h("p", { class: "warn" }, `${t(`days_${kind}`)}: ${problem}`),
      ];
    };
    return h(
      "section",
      { class: "card" },
      h("div", {}, h("h3", {}, t("set_days")), h("p", { class: "muted small" }, t("set_days_text"))),
      h(
        "div",
        { class: "row" },
        this.field(
          t("days_country"),
          this.select([["", t("days_country_auto") + own], ...countries], days.country, (country) =>
            save({ country, region: "" }),
          ),
        ),
        data.days.regions.length > 0 &&
          this.field(
            t("days_region"),
            this.select(
              [
                ["", t("days_region_none")],
                ...data.days.regions
                  .map((item) => [item.id, item.name])
                  .sort((x, y) => x[1].localeCompare(y[1], t.language)),
              ],
              days.region,
              (region) => save({ region }),
            ),
          ),
      ),
      h("div", { class: "row" }, source("holiday"), source("school")),
      state("holiday"),
      state("school"),
    );
  }

  partWhen() {
    const { t, draft } = this;
    const rules = this.rules(draft);
    const { kind } = rules;
    const window = draft.window;
    const daily = ["tomorrow", "today", "check"].includes(kind);
    const opening = ["gate", "door", "window", "fridge"].includes(draft.template);
    const seconds = this.data.options[rules.second] || [];
    // A machine that reports its phase in words has no limit.
    const measured = rules.side && (kind !== "finished" || this.unit());
    return h(
      "section",
      {},
      h("h3", {}, t("when")),
      rules.group === "safety" && draft.template !== "alarm_away" && h("p", { class: "warn" }, t("safety_text")),
      h(
        "div",
        { class: "row" },
        this.field(
          t("name"),
          h("input", {
            value: draft.name,
            maxlength: 80,
            oninput: (event) => this.change({ name: event.target.value }, false),
          }),
        ),
        !rules.many && this.devicePicker(rules),
        rules.second &&
          this.field(
            t(`second_${rules.second}`),
            this.select(
              [
                ...(seconds.some((item) => item.entity_id === draft.second) ? [] : [[draft.second || "", "–"]]),
                ...seconds.map((item) => [item.entity_id, item.name]),
              ],
              draft.second || "",
              (second) => this.change({ second }, false),
            ),
          ),
      ),
      rules.many && this.devicePicker(rules),
      kind === "today" && h("p", { class: "muted" }, t("today_text")),
      draft.template === "ice" && h("p", { class: "muted" }, t("ice_text")),
      kind === "moment" && h("p", { class: "muted" }, t("moment_text")),
      h(
        "div",
        { class: "row" },
        measured &&
          this.field(
            t(rules.side, { unit: this.unit() }),
            this.number(draft.threshold ?? rules.threshold, -1000, 1000000, "any", (threshold) =>
              this.change({ threshold }, false),
            ),
          ),
        daily &&
          this.field(
            t({ check: "check_at", today: "today_at", tomorrow: "day_before" }[kind]),
            this.time(draft.at, (at) => this.change({ at }, false)),
          ),
        kind === "tomorrow" &&
          this.field(
            t("words"),
            h("input", {
              value: draft.filter,
              maxlength: 120,
              placeholder: draft.template === "waste" ? t("words_hint") : "",
              oninput: (event) => this.change({ filter: event.target.value }, false),
            }),
            true,
          ),
        !daily &&
          kind !== "moment" &&
          this.field(
            t(kind === "finished" ? "done_after" : opening ? "open_for" : "lasts_for"),
            this.number(draft.delay / 60, 0, 1440, "any", (n) => this.change({ delay: Math.round(n * 60) }, false)),
          ),
        !daily && [
          this.field(
            t("hours"),
            this.select(
              [
                ["all", t("hours_all")],
                ["window", t("hours_window")],
              ],
              window ? "window" : "all",
              (value) => this.change({ window: value === "all" ? null : { from: "08:00", to: "20:00" } }),
            ),
          ),
          window && [
            this.field(
              t("from"),
              this.time(window.from, (from) => this.change({ window: { ...draft.window, from } }, false)),
            ),
            this.field(
              t("to"),
              this.time(window.to, (to) => this.change({ window: { ...draft.window, to } }, false)),
            ),
          ],
        ],
        kind !== "moment" &&
          this.field(
            t("repeat"),
            this.number(draft.repeat_count, 1, 20, 1, (n) => this.change({ repeat_count: Math.round(n) })),
          ),
        kind !== "moment" &&
          draft.repeat_count > 1 &&
          this.field(
            t("repeat_every"),
            this.number(draft.repeat_interval / 60, 1, 1440, "any", (n) =>
              this.change({ repeat_interval: Math.round(n * 60) }, false),
            ),
          ),
      ),
      this.partNight(),
      this.partDays(),
    );
  }

  partHow() {
    const { t, draft } = this;
    return h(
      "section",
      {},
      h("h3", {}, t("how")),
      h(
        "div",
        { class: "modes", role: "radiogroup", "aria-label": t("how") },
        ["voice", "sound", "silent"].map((mode) =>
          h(
            "button",
            {
              id: `mode-${mode}`,
              role: "radio",
              "aria-checked": String(draft.mode === mode),
              onclick: () => this.change({ mode }),
            },
            t(`mode_${mode}`),
          ),
        ),
      ),
      draft.mode === "silent" && h("p", { class: "muted" }, t("silent_text")),
      draft.mode === "voice" && !this.data.voice && h("p", { class: "warn" }, t("no_voice")),
      draft.mode === "voice" && this.voiceProblem(draft.language || t.language),
      draft.mode === "sound" &&
        h(
          "div",
          { class: "choices" },
          this.data.options.sounds.map((sound) => {
            const name = t(`sound_${sound}`);
            return h(
              "div",
              { class: draft.sound === sound ? "choice on" : "choice" },
              h(
                "label",
                {},
                h("input", {
                  type: "radio",
                  name: "sound",
                  id: `sound-${sound}`,
                  checked: draft.sound === sound,
                  onchange: () => this.change({ sound }),
                }),
                h("span", {}, h("b", {}, name), h("span", { class: "muted small" }, t(`sound_${sound}_text`))),
              ),
              h(
                "button",
                {
                  class: "button icon play",
                  "aria-label": t("listen_sound", { name }),
                  title: t("listen_sound", { name }),
                  onclick: () => {
                    this.audio?.pause();
                    this.audio = new Audio(`${this.static}/sounds/${sound}.mp3`);
                    this.audio.play().catch(() => this.toast(t("error"), true));
                  },
                },
                icon("play", 22),
              ),
            );
          }),
        ),
    );
  }

  // The sentence as it will sound, with an example of the time and the event.
  example() {
    const { draft } = this;
    const t = translator(draft.language || this.t.language);
    const { grammar, examples } = t.texts;
    const known = this.devices(draft.template);
    const names = [draft.entity_id, ...draft.others]
      .slice(0, 2)
      .map((id) => (known.some((device) => device.entity_id === id) ? this.nameOf(id) : t("device_example")));
    const rules = this.rules(draft);
    let value = String(draft.threshold ?? rules.threshold ?? "");
    value = value.replace(".", grammar.decimal);
    // A saved sentence may come from another language.
    const any = (kind) => new RegExp(`\\{\\s*(${this.data.options.tokens[kind].join("|")})\\s*\\}`, "gi");
    return draft.sentence
      .replace(any("duration"), () => longTime(t, Math.max(draft.delay, 60)))
      .replace(any("list"), () => names.join(grammar.and))
      .replace(any("value"), () => `${value} ${this.unit()}`.trim())
      .replace(any("event"), () => examples[draft.template === "waste" ? "waste" : "event"]);
  }

  renderExample() {
    const box = this.shadowRoot.getElementById("example");
    if (box) {
      box.textContent = this.t(this.draft.mode === "voice" ? "will_say" : "will_show", { text: this.example() });
    }
    const title = this.shadowRoot.querySelector(".detail h2");
    if (title?.firstChild) title.firstChild.textContent = this.draft.name;
  }

  partSentence() {
    const { t, draft } = this;
    const input = h("input", {
      id: "sentence",
      value: draft.sentence,
      maxlength: 300,
      oninput: (event) => {
        this.change({ sentence: event.target.value }, false);
        for (const radio of this.shadowRoot.querySelectorAll("input[name=sentence]")) {
          radio.checked = radio.value === event.target.value;
          radio.closest(".choice").classList.toggle("on", radio.checked);
        }
      },
    });
    const { tokens } = translator(draft.language || t.language).texts;
    const label = (value) =>
      value === "duration" && !["gate", "door", "window", "fridge"].includes(draft.template)
        ? "insert_time"
        : `insert_${value}`;
    return h(
      "section",
      {},
      h("h3", {}, t(draft.mode === "voice" ? "say" : "say_sound")),
      this.sentences.length > 0 &&
        h(
          "div",
          { class: "choices", role: "radiogroup", "aria-label": t("say") },
          this.sentences.map((sentence, index) =>
            h(
              "div",
              { class: draft.sentence === sentence ? "choice on" : "choice" },
              h(
                "label",
                {},
                h("input", {
                  type: "radio",
                  name: "sentence",
                  id: `sentence-${index}`,
                  value: sentence,
                  checked: draft.sentence === sentence,
                  onchange: () => this.change({ sentence, language: t.language }),
                }),
                h("span", {}, sentence),
              ),
            ),
          ),
        ),
      h(
        "div",
        { class: "row" },
        this.field(t("edit_sentence"), input, true),
        draft.language &&
          draft.language !== t.language &&
          this.field(
            t("sentence_language"),
            this.select(
              this.data.options.languages.map((item) => [item.id, item.name]),
              draft.language,
              (language) => loadLanguage(language).then(() => this.change({ language })),
            ),
          ),
        this.rules(draft).values.map((value) =>
          h(
            "button",
            {
              class: "button",
              onclick: () => {
                const at = input.selectionStart ?? input.value.length;
                const before = input.value.slice(0, at);
                const space = before && !before.endsWith(" ") ? " " : "";
                this.change({
                  sentence: before + `${space}{${tokens[value]}}` + input.value.slice(input.selectionEnd ?? at),
                });
              },
            },
            t(label(value)),
          ),
        ),
        draft.mode === "voice" &&
          h("button", { class: "button", onclick: () => this.tryIt(true) }, icon("play", 18), t("listen")),
      ),
      draft.mode === "voice" &&
        h(
          "div",
          { class: "choice" },
          h(
            "label",
            {},
            h("input", {
              type: "checkbox",
              id: "chime",
              checked: Boolean(draft.chime),
              onchange: (event) => this.change({ chime: event.target.checked }, false),
            }),
            h("span", {}, h("b", {}, t("chime")), h("span", { class: "muted small" }, t("chime_text"))),
          ),
        ),
      h(
        "p",
        { class: "muted", id: "example" },
        t(draft.mode === "voice" ? "will_say" : "will_show", { text: this.example() }),
      ),
    );
  }

  // "Show only …" above a long list; the choice is remembered on this screen.
  filter(what, count) {
    if (!count) return null;
    const { t } = this;
    return h(
      "label",
      { class: "filter" },
      h("input", {
        type: "checkbox",
        id: `only-${what}`,
        checked: this.only[what],
        onchange: (event) => {
          this.only[what] = event.target.checked;
          setOnly(what, event.target.checked);
          this.renderMain();
        },
      }),
      h("span", {}, t(`only_${what}`)),
      this.only[what] && h("span", { class: "muted small" }, t("hidden_count", { count })),
    );
  }

  // Check boxes with a volume, used by an alert and by the settings.
  speakers(chosen, change) {
    const { t } = this;
    const list = [...this.data.options.speakers];
    for (const speaker of chosen) {
      if (!list.some((item) => item.entity_id === speaker.entity_id)) {
        list.push({ entity_id: speaker.entity_id, name: speaker.entity_id, available: false });
      }
    }
    // A picked speaker stays in sight even when it is not available.
    const hideable = list.filter(
      (speaker) => !speaker.available && !chosen.some((item) => item.entity_id === speaker.entity_id),
    );
    const shown = this.only.available ? list.filter((speaker) => !hideable.includes(speaker)) : list;
    const filter = this.filter("available", hideable.length);
    const volumes = [["", t("volume_keep")]];
    for (let percent = 5; percent <= 100; percent += 5) volumes.push([percent, `${percent} %`]);
    const choices = h(
      "div",
      { class: "choices" },
      shown.map((speaker) => {
        const mine = chosen.find((item) => item.entity_id === speaker.entity_id);
        const about = [speaker.area, !speaker.available && t("unavailable")].filter(Boolean).join(", ");
        const volume =
          mine &&
          speaker.can_set_volume &&
          this.select(
            volumes,
            mine.volume === null ? "" : Math.max(5, Math.round((mine.volume * 100) / 5) * 5),
            (value) => {
              mine.volume = value === "" ? null : Number(value) / 100;
              change([...chosen], false);
            },
          );
        if (volume) {
          volume.setAttribute("aria-label", t("volume", { name: speaker.name }));
          volume.id = `volume-${speaker.entity_id}`;
        }
        return h(
          "div",
          { class: mine ? "choice on" : "choice" },
          h(
            "label",
            {},
            h("input", {
              type: "checkbox",
              id: `speaker-${speaker.entity_id}`,
              checked: Boolean(mine),
              onchange: (event) =>
                change(
                  event.target.checked
                    ? [...chosen, { entity_id: speaker.entity_id, volume: null }]
                    : chosen.filter((item) => item !== mine),
                  true,
                ),
            }),
            h("span", {}, h("b", {}, speaker.name), about && h("span", { class: "muted small" }, about)),
          ),
          volume,
        );
      }),
    );
    return [filter, shown.length ? choices : h("p", { class: "muted" }, t("none_available"))];
  }

  // A Slovak sentence read by an English voice cannot be understood.
  voiceProblem(language) {
    const { settings, options } = this.data;
    const code = language === "nb" ? "no" : language;
    const asked = options.voices.filter((item) => !settings.tts || item.entity_id === settings.tts);
    if (!asked.length || asked.some((item) => !item.languages || item.languages.includes(code))) return null;
    return h("p", { class: "warn" }, this.t("voice_language", { voice: asked[0].name }));
  }

  // What the alert does at night, next to the other hours and days.
  partNight() {
    const { t, draft } = this;
    const { quiet } = this.data.settings;
    if (!quiet.enabled) return h("p", { class: "muted" }, t("quiet_none"));
    const { kind } = this.rules(draft);
    // "Tomorrow" or "somebody is ringing" would make no sense in the morning.
    const now = kind === "tomorrow" || kind === "moment";
    const usual = t(now ? "quiet_mute" : `quiet_${quiet.policy}`);
    const choice = this.select(
      [
        ["default", t("quiet_default", { what: usual })],
        ["mute", t("quiet_mute")],
        ...(now ? [] : [["morning", t("quiet_morning")]]),
        ["speak", t("quiet_speak")],
      ],
      draft.quiet,
      (value) => this.change({ quiet: value }),
    );
    choice.id = "quiet";
    return [
      h("div", { class: "row" }, this.field(`${t("quiet_what")} (${quiet.from} – ${quiet.to})`, choice)),
      draft.quiet === "speak"
        ? h("p", { class: "muted" }, t("quiet_speaks", quiet))
        : draft.mobile.enabled && h("p", { class: "muted" }, t("quiet_phone")),
    ];
  }

  partSpeakers() {
    const { t, draft } = this;
    return h(
      "section",
      {},
      draft.mode !== "silent" && [
        h("h3", {}, t(draft.mode === "voice" ? "speaker_voice" : "speaker_sound")),
        !this.data.options.speakers.length && h("p", { class: "warn" }, t("no_speakers")),
        this.speakers(draft.speakers, (speakers, redraw) => this.change({ speakers }, redraw)),
      ],
    );
  }

  // A list of views, with a field for an address that is not in the list.
  viewPicker(label, path, change) {
    const { t } = this;
    const listed = !path || this.views.some((view) => view.path === path);
    const own = this.ownPath || !listed;
    const select = this.select(
      [["", t("view_none")], ...this.views.map((view) => [view.path, view.title]), [OWN_PATH, t("view_own")]],
      own ? OWN_PATH : path,
      (value) => {
        this.ownPath = value === OWN_PATH;
        change(value === OWN_PATH ? path : value);
      },
    );
    return [
      this.field(label, select, true),
      own &&
        this.field(
          t("view_path"),
          h("input", {
            value: path,
            placeholder: t("view_path_hint"),
            autocapitalize: "none",
            spellcheck: "false",
            onchange: (event) => change(event.target.value.trim()),
          }),
          true,
        ),
    ];
  }

  popupTimes(value, lasts = true) {
    const usual = POPUP_TIMES.filter((seconds) => seconds || lasts);
    const times = usual.includes(value) ? usual : [value, ...usual];
    return times.map((seconds) => [seconds, seconds ? shortTime(this.t, seconds) : this.t("popup_until")]);
  }

  partView() {
    const { t, draft } = this;
    const { popup } = draft;
    return [
      h(
        "section",
        {},
        h("h3", {}, t("view")),
        h("div", { class: "row" }, this.viewPicker(t("view_label"), draft.path, (path) =>
          this.change({ path, navigate: draft.navigate && Boolean(path) }))),
        h("p", { class: "muted" }, t("view_text")),
      ),
      h(
        "section",
        {},
        h(
          "div",
          { class: "title" },
          h("h3", {}, t("popup")),
          this.toggle(t("popup"), popup.enabled, (enabled) => this.change({ popup: { ...popup, enabled } })),
        ),
        popup.enabled &&
          h(
            "div",
            { class: "row" },
            this.field(
              t("popup_for"),
              this.select(this.popupTimes(popup.seconds, this.rules(draft).lasts), popup.seconds, (value) =>
                this.change({ popup: { ...draft.popup, seconds: Number(value) } }, false),
              ),
            ),
            draft.path &&
              this.field(
                t("popup_button"),
                h("input", {
                  value: popup.button,
                  maxlength: 40,
                  oninput: (event) => this.change({ popup: { ...draft.popup, button: event.target.value } }, false),
                }),
                true,
              ),
          ),
        popup.enabled && !draft.path && h("p", { class: "muted" }, t("popup_no_view")),
      ),
      h(
        "section",
        {},
        h(
          "div",
          { class: "title" },
          h("h3", {}, t("navigate")),
          this.toggle(t("navigate"), draft.navigate, (navigate) => this.change({ navigate }), !draft.path),
        ),
        h(
          "p",
          { class: "muted" },
          t("navigate_text"),
          " ",
          !draft.path ? t("navigate_no_view") : "",
        ),
        draft.navigate && this.screens(),
      ),
    ];
  }

  // Which screens switch to the view: all that may, or only the picked ones.
  screens() {
    const { t, draft } = this;
    const mine = screenId();
    const chosen = draft.screens;
    const list = this.data.screens.filter((screen) => screen.allowed || chosen?.includes(screen.id));
    for (const id of chosen || []) {
      if (!list.some((screen) => screen.id === id)) list.push({ id, name: t("screen_gone"), active: false, allowed: true });
    }
    if (!list.length) return h("p", { class: "warn" }, t("no_screens"));
    const which = this.field(
      t("screens"),
      this.select(
        [
          ["all", t("screens_all")],
          ["some", t("screens_some")],
        ],
        chosen ? "some" : "all",
        (value) => this.change({ screens: value === "all" ? null : [] }),
      ),
    );
    if (!chosen) {
      const names = list.map((screen) => screen.name).join(", ");
      return [h("div", { class: "row" }, which), h("p", { class: "muted" }, t("screens_now", { names }))];
    }
    const hideable = list.filter((screen) => !screen.active && !chosen.includes(screen.id));
    const shown = this.only.active ? list.filter((screen) => !hideable.includes(screen)) : list;
    return [
      h("div", { class: "row" }, which),
      this.filter("active", hideable.length),
      shown.length
        ? h(
            "div",
            { class: "choices" },
            shown.map((screen) => {
              const on = chosen.includes(screen.id);
              const about = [
                screen.id === mine && t("set_here"),
                !screen.allowed ? t("screen_refused") : t(screen.active ? "screen_active" : "screen_inactive"),
              ].filter(Boolean);
              return h(
                "div",
                { class: on ? "choice on" : "choice" },
                h(
                  "label",
                  {},
                  h("input", {
                    type: "checkbox",
                    id: `screen-${screen.id}`,
                    checked: on,
                    onchange: (event) =>
                      this.change({
                        screens: event.target.checked ? [...chosen, screen.id] : chosen.filter((id) => id !== screen.id),
                      }),
                  }),
                  h("span", {}, h("b", {}, screen.name), h("span", { class: "muted small" }, about.join(", "))),
                ),
              );
            }),
          )
        : h("p", { class: "muted" }, t("none_active")),
      h("p", { class: "muted small" }, t("screens_more")),
    ];
  }

  setScreen(values) {
    return this.attempt(() =>
      this.send("set_screen", { screen_id: screenId(), device: deviceName(), navigate: mayNavigate(), ...values }),
    );
  }

  phones(chosen, change) {
    const list = [...this.data.options.phones];
    for (const id of chosen) {
      if (!list.some((phone) => phone.id === id)) list.push({ id, name: id, system: this.t("unavailable") });
    }
    if (!list.length) return h("p", { class: "muted" }, this.t("no_phones"));
    return h(
      "div",
      { class: "choices" },
      list.map((phone) =>
        h(
          "div",
          { class: chosen.includes(phone.id) ? "choice on" : "choice" },
          h(
            "label",
            {},
            h("input", {
              type: "checkbox",
              id: `phone-${phone.id}`,
              checked: chosen.includes(phone.id),
              onchange: (event) =>
                change(event.target.checked ? [...chosen, phone.id] : chosen.filter((id) => id !== phone.id)),
            }),
            h("span", {}, h("b", {}, phone.name), h("span", { class: "muted small" }, phone.system)),
          ),
        ),
      ),
    );
  }

  partPhone() {
    const { t, draft } = this;
    const { mobile } = draft;
    return h(
      "section",
      {},
      h(
        "div",
        { class: "title" },
        h("h3", {}, t("phone")),
        this.toggle(t("phone"), mobile.enabled, (enabled) => this.change({ mobile: { ...mobile, enabled } })),
      ),
      mobile.enabled && this.phones(mobile.targets, (targets) => this.change({ mobile: { ...mobile, targets } })),
      h("p", { class: "muted" }, t("phone_text")),
    );
  }

  // -- suggestions ------------------------------------------------------------

  ideas() {
    const { t, data } = this;
    const rooms = new Set();
    let loose = false;
    for (const { match } of Object.values(data.devices)) {
      for (const device of match) {
        if (device.area) rooms.add(device.area);
        else loose = true;
      }
    }
    const used = new Set(
      data.alerts.flatMap((alert) => [alert.entity_id, ...alert.others].map((id) => `${alert.template} ${id}`)),
    );
    const here = (device) => !this.room || (this.room === "-" ? !device.area : device.area === this.room);
    const parts = [];
    const missing = [];
    let count = 0;
    for (const group of GROUPS) {
      const cards = [];
      for (const rules of data.templates.filter((item) => item.group === group)) {
        const { match, other } = data.devices[rules.id];
        const devices = match.filter(here);
        if (devices.length) {
          count += rules.many ? 1 : devices.filter((device) => !device.idle).length;
          cards.push(this.idea(rules, devices, used));
        } else if (!match.length && other.length && !this.room) cards.push(this.idea(rules, [], used, other));
        else if (!match.length && !other.length) missing.push(rules);
      }
      if (cards.length) {
        parts.push(h("h2", { class: "part" }, t(`group_${group}`)), h("div", { class: "grid ideas" }, cards));
      }
    }
    const filter = this.select(
      [
        ["", t("all_rooms")],
        ...[...rooms].sort((x, y) => x.localeCompare(y)).map((room) => [room, room]),
        ...(loose && rooms.size ? [["-", t("no_room")]] : []),
      ],
      this.room,
      (room) => {
        this.room = room;
        this.renderMain();
      },
    );
    filter.id = "room";
    return h(
      "div",
      {},
      h("h2", { class: "part" }, t("ideas_title")),
      h(
        "div",
        { class: "row intro" },
        h("p", { class: "muted field wide" }, count ? t("ideas_count", { count }) : t("ideas_none")),
        rooms.size > 0 && this.field(t("room"), filter),
      ),
      parts.length ? parts : this.room && h("p", { class: "muted" }, t("ideas_room_none")),
      !this.room &&
        missing.length > 0 && [
          h("h2", { class: "part" }, t("ideas_missing")),
          h(
            "div",
            { class: "grid" },
            missing.map((rules) =>
              h(
                "div",
                { class: "card idea off" },
                icon(rules.icon, 24),
                h("div", {}, h("b", {}, t(rules.id)), h("p", { class: "muted" }, t(`${rules.id}_missing`))),
              ),
            ),
          ),
        ],
    );
  }

  // One kind of alert, with a button for every device it could watch.
  idea(rules, devices, used, other = []) {
    const { t } = this;
    const isUsed = (device) => used.has(`${rules.id} ${device.entity_id}`);
    const byHand = !devices.length;
    // What nobody uses waits behind a button, unless there is nothing else.
    const busy = devices.filter((device) => !device.idle);
    let body;
    if (rules.many || byHand) {
      const list = byHand ? other.slice(0, 1) : busy.length ? busy : devices;
      const names = list.slice(0, 3).map((device) => device.name);
      const rest = list.length - names.length;
      body = [
        h(
          "p",
          { class: "muted" },
          byHand ? t("by_hand") : names.join(", ") + (rest > 0 ? ` + ${rest}` : ""),
          !byHand && devices.some(isUsed) && ` · ${t("already")}`,
        ),
        h(
          "button",
          {
            class: "button",
            onclick: () =>
              this.create(
                rules.id,
                list[0].entity_id,
                byHand ? [] : list.map((device) => device.entity_id),
              ),
          },
          byHand || list.length === 1 ? t("set_up") : t("set_up_all", { count: list.length }),
        ),
      ];
    } else {
      const open = this.expanded.has(rules.id);
      const shown = open ? devices : busy.slice(0, CHIPS);
      body = h(
        "div",
        { class: "chips" },
        shown.map((device) =>
          h(
            "button",
            {
              class: isUsed(device) ? "chip used" : "chip",
              title: [device.area, device.idle && t("idle")].filter(Boolean).join(", ") || undefined,
              onclick: () => this.create(rules.id, device.entity_id),
            },
            isUsed(device) ? "✓ " : "+ ",
            device.name,
          ),
        ),
        shown.length < devices.length &&
          h(
            "button",
            {
              class: "chip more",
              onclick: () => {
                this.expanded.add(rules.id);
                this.renderMain();
              },
            },
            t(shown.length < busy.length ? "show_more" : "show_idle", { count: devices.length - shown.length }),
          ),
      );
    }
    return h(
      "div",
      { class: "card idea" },
      h("div", { class: "what" }, icon(rules.icon, 28), h("b", {}, t(rules.id))),
      body,
    );
  }

  // -- settings ---------------------------------------------------------------

  settings() {
    const { t, data } = this;
    const { settings } = data;
    const { quiet } = settings;
    const save = (changes, redraw = false) => {
      this.saveSettings(changes);
      if (redraw) this.renderMain();
    };
    const here = h(
      "section",
      { class: "card" },
      h("div", {}, h("h3", {}, t("set_here")), h("p", { class: "muted small" }, t("set_here_text"))),
      this.line(t("here_popups"), t("here_popups_text"), mayShowPopups(), allowPopups),
      this.line(t("here_navigate"), t("here_navigate_text"), mayNavigate(), async (allow) => {
        allowNavigate(allow);
        await this.setScreen({});
        this.renderMain();
      }),
      mayNavigate() &&
        h(
          "div",
          { class: "row" },
          this.field(
            t("here_name"),
            h("input", {
              id: "screen-name",
              value: data.screens.find((screen) => screen.id === screenId())?.name || "",
              maxlength: 60,
              placeholder: t("here_name_hint"),
              onchange: (event) => event.target.value.trim() && this.setScreen({ name: event.target.value }),
            }),
            true,
          ),
        ),
    );
    if (!data.is_admin) return h("div", { class: "settings" }, here);

    return h(
      "div",
      { class: "settings" },
      h(
        "section",
        { class: "card" },
        h("h3", {}, t("set_voice")),
        !data.voice && h("p", { class: "warn" }, t("no_voice")),
        h(
          "div",
          { class: "row" },
          this.field(
            t("set_tts"),
            this.select(
              [["", t("set_auto")], ...data.options.voices.map((voice) => [voice.entity_id, voice.name])],
              settings.tts,
              (tts) => save({ tts }),
            ),
          ),
          this.field(
            t("set_language"),
            this.select(
              [
                ["", t("set_language_auto", { name: data.options.languages.find((item) => item.id === data.automatic).name })],
                ...data.options.languages.map((item) => [item.id, item.name]),
              ],
              settings.language,
              (language) => save({ language }),
            ),
          ),
        ),
        h("p", { class: "muted small" }, t("set_language_text")),
        !data.options.languages.find((item) => item.id === data.language).reviewed &&
          h("p", { class: "muted" }, t("unreviewed")),
        this.voiceProblem(data.language),
        h("p", { class: "muted small" }, t("set_speakers")),
        data.options.speakers.length || settings.speakers.length
          ? this.speakers(settings.speakers, (speakers, redraw) => save({ speakers }, redraw))
          : h("p", { class: "warn" }, t("no_speakers")),
      ),
      this.setDays(),
      h(
        "section",
        { class: "card" },
        this.line(
          h("h3", {}, t("set_night")),
          t("set_night_text"),
          quiet.enabled,
          (enabled) => save({ quiet: { ...quiet, enabled } }, true),
          t("set_night"),
        ),
        quiet.enabled &&
          h(
            "div",
            { class: "row" },
            this.field(
              t("from"),
              this.time(quiet.from, (from) => save({ quiet: { ...this.data.settings.quiet, from } })),
            ),
            this.field(
              t("to"),
              this.time(quiet.to, (to) => save({ quiet: { ...this.data.settings.quiet, to } })),
            ),
            this.field(
              t("set_policy"),
              this.select(
                [
                  ["morning", t("quiet_morning")],
                  ["mute", t("quiet_mute")],
                ],
                quiet.policy,
                (policy) => save({ quiet: { ...this.data.settings.quiet, policy } }),
              ),
              true,
            ),
          ),
      ),
      h(
        "section",
        { class: "card" },
        h("div", {}, h("h3", {}, t("set_screen")), h("p", { class: "muted small" }, t("set_screen_text"))),
        h(
          "div",
          { class: "row" },
          this.field(
            t("set_popup"),
            this.select(this.popupTimes(settings.popup_seconds), settings.popup_seconds, (value) =>
              save({ popup_seconds: Number(value) }),
            ),
          ),
          this.viewPicker(t("set_view"), settings.path, (path) => save({ path }, true)),
        ),
        h("p", { class: "muted small" }, t("set_phones")),
        this.phones(settings.phones, (phones) => save({ phones }, true)),
      ),
      here,
    );
  }

  line(title, text, on, change, label = title) {
    return h(
      "div",
      { class: "title", style: "margin: 0" },
      h("div", {}, title, h("p", { class: "muted small" }, text)),
      this.toggle(label, on, change),
    );
  }
}

if (!customElements.get("zapny-talk-to-me-panel")) customElements.define("zapny-talk-to-me-panel", TalkPanel);
