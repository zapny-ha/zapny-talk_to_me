// Loaded on every page of Home Assistant: the sidebar icon, pop-ups and
// switching to a view. It connects to nothing but this Home Assistant.

import { h } from "./dom.js";
import { SIDEBAR, icon } from "./icons.js";
import { loadLanguage, translator } from "./i18n.js";
import { deviceName, mayNavigate, mayShowPopups, screenId } from "./local.js";

window.customIcons = window.customIcons || {};
window.customIcons.zapny = {
  ...(window.customIcons.zapny || {}),
  getIcon: ((previous) => async (name) => {
    if (name === "talk-to-me") return { path: SIDEBAR, viewBox: "0 0 24 24" };
    return previous ? previous(name) : { path: "", viewBox: "0 0 24 24" };
  })(window.customIcons.zapny?.getIcon),
};

// The sidebar may be drawn before this file arrives, and Home Assistant does not
// look for a missing icon again. Ask it to.
function repairIcons(root = document) {
  for (const element of root.querySelectorAll("*")) {
    if (element.localName === "ha-icon" && element.icon === "zapny:talk-to-me" && !element._path) {
      element.icon = "mdi:home-sound-out";
      element.updateComplete?.then(() => {
        element.icon = "zapny:talk-to-me";
      });
    }
    if (element.shadowRoot) repairIcons(element.shadowRoot);
  }
}

const STYLE = `
dialog { border: 0; padding: 16px; margin: auto; background: none; box-sizing: border-box;
  width: 100%; max-width: 492px; max-height: 100dvh; overflow: auto; outline: none;
  font-family: var(--ha-font-family-body, Roboto, system-ui, sans-serif); line-height: 1.4;
  color: var(--primary-text-color, #0f172a); }
dialog::backdrop { background: rgba(15, 23, 42, .55); }
.card { background: var(--card-background-color, #fff); border-radius: 14px; overflow: hidden; }
.card + .card { margin-top: 12px; }
.body { padding: 26px 26px 20px; }
.head { display: flex; gap: 16px; align-items: center; }
.sign { width: 56px; height: 56px; border-radius: 12px; background: #fde9d3; color: #9a4a00;
  display: grid; place-items: center; flex: none; }
h2 { margin: 0; font-size: 23px; line-height: 1.25; overflow-wrap: anywhere; min-width: 0; }
.buttons { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 24px; }
button { flex: 1 1 160px; min-height: 50px; padding: 8px 16px; border-radius: 7px; cursor: pointer;
  font: 600 16px var(--ha-font-family-body, Roboto, system-ui, sans-serif);
  border: 1px solid var(--divider-color, #cbd5e1); background: none; color: inherit; }
button.primary { background: #0369a1; border-color: #0369a1; color: #fff; }
button:focus-visible { outline: 3px solid #38bdf8; outline-offset: 2px; }
.left { padding: 0 26px 16px; font-size: 14px; color: var(--secondary-text-color, #526075); }
.track { height: 6px; background: var(--divider-color, #dbe4ee); }
.bar { height: 100%; background: #0369a1; }
`;

const RETRY = 15000;
const NAMESPACE = "zapny_talk_to_me";

export function goTo(path) {
  // Only inside this Home Assistant.
  if (!path || !path.startsWith("/") || path.startsWith("//") || path.includes("\\")) return;
  const app = document.querySelector("home-assistant");
  if (!app) {
    window.location.assign(path);
    return;
  }
  history.pushState(null, "", path);
  window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
}

class Popups {
  constructor(connection) {
    this.connection = connection;
    this.popups = [];
    this.host = document.createElement("zapny-talk-to-me-popups");
    this.root = this.host.attachShadow({ mode: "open" });
    this.dialog = h("dialog", { tabindex: "-1" });
    this.dialog.addEventListener("cancel", (event) => {
      event.preventDefault();
      for (const popup of this.popups) this.dismiss(popup);
    });
    this.root.append(h("style", {}, STYLE), this.dialog);
    document.body.append(this.host);
    // After a restart Home Assistant answers sooner than this integration runs,
    // so the automatic renewal of subscriptions would come too early.
    connection.addEventListener("ready", () => this.connect());
  }

  async connect() {
    clearTimeout(this.retry);
    try {
      await this.connection.subscribeMessage((message) => this.receive(message), {
        type: `${NAMESPACE}/screen`,
        screen_id: screenId(),
        device: deviceName(),
        navigate: mayNavigate(),
      }, { resubscribe: false });
    } catch {
      // Not set up yet, or Home Assistant is still starting.
      this.retry = setTimeout(() => this.connect(), RETRY);
    }
  }

  receive(message) {
    if (message.type === "popups") this.show(message.popups);
    else if (message.type === "navigate") this.navigate(message.path);
    else if (message.type === "stopped") {
      this.show([]);
      clearTimeout(this.retry);
      this.retry = setTimeout(() => this.connect(), 3000);
    }
  }

  navigate(path) {
    if (!mayNavigate() || document.visibilityState !== "visible") return;
    // Do not pull the page away from somebody who is editing.
    if (window.location.search.includes("edit=1") || window.zapnyTalkToMeEditing) return;
    if (window.location.pathname + window.location.search !== path) goTo(path);
  }

  async show(popups) {
    const turn = (this.turn = (this.turn || 0) + 1);
    if (popups.length) await loadLanguage(popups[0].language);
    if (turn !== this.turn) return; // Something newer came in the meantime.
    const now = performance.now();
    this.popups = mayShowPopups()
      ? popups.map((popup) => ({
          ...popup,
          end: popup.remaining === null ? null : now + popup.remaining * 1000,
        }))
      : [];
    clearInterval(this.timer);
    this.dialog.replaceChildren(...this.popups.map((popup) => this.card(popup)));
    if (!this.popups.length) {
      if (this.dialog.open) this.dialog.close();
      return;
    }
    this.dialog.setAttribute("aria-label", this.popups.map((popup) => popup.text).join(" "));
    if (!this.dialog.open) {
      this.dialog.showModal();
      // Enter pressed by somebody who is typing must not press a button.
      this.dialog.focus();
    }
    this.tick();
    this.timer = setInterval(() => this.tick(), 1000);
  }

  card(popup) {
    const t = translator(popup.language);
    popup.label = h("div", { class: "left" });
    popup.bar = h("div", { class: "bar" });
    return h(
      "div",
      { class: "card" },
      h(
        "div",
        { class: "body" },
        h("div", { class: "head" }, h("span", { class: "sign" }, icon(popup.icon, 32)), h("h2", {}, popup.text)),
        h(
          "div",
          { class: "buttons" },
          popup.path &&
            h(
              "button",
              {
                class: "primary",
                onclick: () => {
                  this.dismiss(popup);
                  goTo(popup.path);
                },
              },
              popup.button || t("popup_open"),
            ),
          h("button", { onclick: () => this.dismiss(popup) }, t("popup_hide")),
        ),
      ),
      popup.end !== null && popup.label,
      popup.end !== null && h("div", { class: "track" }, popup.bar),
    );
  }

  tick() {
    const now = performance.now();
    let expired = false;
    for (const popup of this.popups) {
      if (popup.end === null) continue;
      const left = Math.max(0, Math.ceil((popup.end - now) / 1000));
      const clock = `${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}`;
      popup.label.textContent = translator(popup.language)("popup_left", { time: clock });
      popup.bar.style.width = `${Math.min(100, (left / popup.seconds) * 100)}%`;
      // Home Assistant closes it too; this is for a screen that lost the connection.
      expired = expired || left === 0;
    }
    if (expired) {
      const rest = this.popups.filter((popup) => popup.end === null || popup.end > now);
      this.show(rest.map((popup) => ({ ...popup, remaining: popup.end === null ? null : (popup.end - now) / 1000 })));
    }
  }

  dismiss(popup) {
    this.show(
      this.popups
        .filter((item) => item !== popup)
        .map((item) => ({ ...item, remaining: item.end === null ? null : (item.end - performance.now()) / 1000 })),
    );
    this.connection
      .sendMessagePromise({ type: `${NAMESPACE}/dismiss`, popup_id: popup.id, key: popup.key })
      .catch(() => {});
  }
}

async function start() {
  if (window.zapnyTalkToMeScreen || !window.hassConnection) return;
  window.zapnyTalkToMeScreen = true;
  const { conn } = await window.hassConnection;
  await new Popups(conn).connect();
}

start();
for (const delay of [0, 1500, 5000]) setTimeout(() => repairIcons(), delay);
