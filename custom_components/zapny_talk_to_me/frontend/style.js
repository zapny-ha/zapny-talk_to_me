export const STYLE = `
:host { --blue: #0369a1; --blue-text: #0369a1; --blue-soft: #e8f3fa; --line: var(--divider-color, #e2e8f0);
  --field-line: #94a3b8; --field: var(--primary-background-color, #f8fafc);
  --card: var(--card-background-color, #fff); --text: var(--primary-text-color, #0f172a);
  --muted: var(--secondary-text-color, #526075); --off: #7b8799;
  display: flex; flex-direction: column; height: 100dvh; box-sizing: border-box; color: var(--text);
  background: var(--primary-background-color, #f8fafc); line-height: 1.4;
  font-family: var(--ha-font-family-body, Roboto, system-ui, sans-serif); }
:host([dark]) { --blue-text: #7cc4ee; --blue-soft: rgba(56, 152, 210, .18); --field-line: #64748b; }
* { box-sizing: border-box; }
[hidden] { display: none !important; }
header { background: var(--card); border-bottom: 1px solid var(--line); padding: 12px 24px; display: flex;
  flex-wrap: wrap; gap: 8px 12px; align-items: center; }
header .brand { flex: 1 1 200px; min-width: 0; display: flex; gap: 12px; align-items: center; }
header img { width: 42px; height: 42px; flex: none; }
h1 { margin: 0; font-size: 19px; font-weight: 700; }
h2 { margin: 0; font-size: 19px; overflow-wrap: anywhere; }
h3 { margin: 0; font-size: 15px; font-weight: 700; }
p { margin: 0; }
.muted { color: var(--muted); font-size: 14px; }
.small { font-size: 13px; }
.master { display: flex; gap: 8px; align-items: center; font-size: 14px; font-weight: 600; }
nav { background: var(--card); border-bottom: 1px solid var(--line); padding: 0 24px; display: flex; gap: 24px;
  overflow-x: auto; flex: none; }
nav button { border: 0; background: none; padding: 13px 2px; font: 500 15px inherit; font-family: inherit;
  font-size: 15px; color: var(--muted); border-bottom: 3px solid transparent; cursor: pointer; white-space: nowrap; }
nav button[aria-selected="true"] { color: var(--blue-text); border-color: var(--blue-text); font-weight: 600; }
main { flex: 1; min-height: 0; overflow-y: auto; padding: 20px 24px 32px; }
.split { display: grid; grid-template-columns: 340px minmax(0, 1fr); gap: 18px; align-items: start; }
.card { background: var(--card); border: 1px solid var(--line); border-radius: 10px; min-width: 0; }
.list { overflow: hidden; }
.item { display: flex; align-items: center; border-bottom: 1px solid var(--line); padding-right: 12px; }
.item.current { background: var(--blue-soft); }
.item > button { flex: 1; min-width: 0; display: flex; align-items: center; gap: 12px; padding: 13px 8px 13px 16px;
  border: 0; background: none; color: inherit; font: inherit; text-align: left; cursor: pointer; }
.item svg { color: var(--muted); }
.item.on svg { color: var(--blue-text); }
.item b { display: block; font-size: 15px; font-weight: 600; overflow-wrap: anywhere; }
.item .live { color: #b45309; font-weight: 600; }
:host([dark]) .item .live { color: #fbbf24; }
.pad { padding: 14px 16px; }
.button { min-height: 44px; border-radius: 7px; padding: 8px 16px; font: 600 14px inherit; font-family: inherit;
  font-size: 14px; display: inline-flex; align-items: center; justify-content: center; gap: 8px; cursor: pointer;
  background: var(--card); color: var(--text); border: 1px solid var(--field-line); }
.button.primary { background: var(--blue); border-color: var(--blue); color: #fff; }
.button.danger { color: #b91c1c; border-color: #dc2626; }
:host([dark]) .button.danger { color: #fca5a5; }
.button.wide { width: 100%; }
.button.icon { width: 44px; padding: 0; border: 0; background: none; color: inherit; flex: none; }
.button.play { color: var(--blue-text); }
.button:disabled { opacity: .5; cursor: default; }
:focus-visible { outline: 3px solid #38bdf8; outline-offset: 1px; }
.head { position: sticky; top: -20px; z-index: 1; background: var(--card); border-radius: 10px 10px 0 0;
  display: flex; flex-wrap: wrap; gap: 10px 12px; align-items: center; padding: 14px 20px; }
.head h2 { flex: 1 1 200px; min-width: 0; }
.actions { display: flex; gap: 8px; flex-wrap: wrap; }
section { padding: 16px 20px; border-top: 1px solid var(--line); display: flex; flex-direction: column; gap: 12px; }
.row { display: flex; flex-wrap: wrap; gap: 12px; align-items: flex-end; }
.title { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin: -8px 0; }
.title div { min-width: 0; }
.field { flex: 1 1 180px; min-width: 0; }
.field.wide { flex: 2 1 300px; }
section > .field.wide { flex: none; }
.field label, .field .label { display: block; font-size: 13px; color: var(--muted); margin-bottom: 5px; }
input:not([type="checkbox"], [type="radio"]), select, textarea { width: 100%; min-height: 44px; padding: 0 12px;
  border: 1px solid var(--field-line); border-radius: 7px; background: var(--field); color: var(--text);
  font-family: inherit; font-size: 16px; color-scheme: light; }
:host([dark]) input, :host([dark]) select { color-scheme: dark; }
input[type="checkbox"]:not([role]), input[type="radio"] { width: 18px; height: 18px; margin: 0; flex: none;
  accent-color: var(--blue); }
.choices { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 250px), 1fr)); gap: 8px; }
.filter { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 10px; min-height: 44px; cursor: pointer; }
.choice { display: flex; align-items: center; gap: 8px; min-height: 52px; padding: 4px 8px 4px 14px; min-width: 0;
  border: 1px solid var(--field-line); border-radius: 7px; }
.choice.on { border-color: var(--blue-text); background: var(--blue-soft); }
.choice label { flex: 1; min-width: 0; min-height: 44px; display: flex; align-items: center; gap: 10px; cursor: pointer; }
.choice label > span { min-width: 0; overflow-wrap: anywhere; }
.choice b { display: block; font-size: 15px; font-weight: 600; }
.choice select { width: 118px; flex: none; font-size: 14px; padding: 0 6px; }
.modes { display: flex; flex-wrap: wrap; gap: 4px; padding: 4px; background: var(--field); border-radius: 10px;
  border: 1px solid var(--line); }
.modes button { flex: 1 1 140px; min-height: 44px; border: 0; border-radius: 7px; background: none; color: inherit;
  font: 600 15px inherit; font-family: inherit; font-size: 15px; cursor: pointer; }
.modes button[aria-checked="true"] { background: var(--blue); color: #fff; }
.switch { appearance: none; flex: none; width: 52px; height: 44px; margin: 0; cursor: pointer; border-radius: 8px;
  background: radial-gradient(circle at 17px 22px, #fff 0 10.500px, transparent 11px),
    linear-gradient(var(--off), var(--off)) center / 46px 28px no-repeat; position: relative;
  clip-path: inset(8px 3px round 14px); }
.switch:checked { background: radial-gradient(circle at 35px 22px, #fff 0 10.500px, transparent 11px),
    linear-gradient(var(--blue), var(--blue)) center / 46px 28px no-repeat; }
.switch:disabled { opacity: .5; cursor: default; }
.toggle { display: inline-flex; border-radius: 8px; flex: none; }
.toggle:focus-within:has(:focus-visible) { outline: 3px solid #38bdf8; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 250px), 1fr)); gap: 14px;
  margin: 0 0 28px; }
.idea { padding: 18px; display: flex; flex-direction: column; gap: 12px; align-items: flex-start; }
.idea > div { min-width: 0; }
.idea > p { flex: 1; overflow-wrap: anywhere; }
.idea .what { display: flex; gap: 12px; align-items: center; }
.idea.off > div { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.idea svg { color: var(--blue-text); }
.idea b { font-size: 16px; }
.idea.off { border-style: dashed; background: none; }
.idea.off svg { color: var(--muted); }
.chips { display: flex; flex-wrap: wrap; gap: 8px; }
.chip { min-height: 40px; padding: 6px 14px; border-radius: 20px; border: 1px solid var(--field-line);
  background: none; color: inherit; font: inherit; font-size: 14px; cursor: pointer; text-align: left;
  overflow-wrap: anywhere; max-width: 100%; }
.chip:hover { background: var(--blue-soft); }
.chip.used { color: var(--muted); border-style: dashed; }
.chip.more { border-color: transparent; color: var(--blue-text); font-weight: 600; }
.more { margin-top: 8px; }
.intro { margin: -4px 0 20px; }
.ideas { grid-template-columns: repeat(auto-fill, minmax(min(100%, 320px), 1fr)); }
.part { font-size: 17px; margin: 0 0 12px; }
.note { padding: 12px 16px; border-radius: 10px; background: var(--blue-soft); font-size: 14px;
  display: flex; flex-wrap: wrap; gap: 8px 12px; align-items: center; margin-bottom: 14px; }
.note span { flex: 1 1 200px; }
.warn { background: #fde9d3; color: #7c3a00; padding: 10px 14px; border-radius: 7px; font-size: 14px; }
.settings { display: flex; flex-direction: column; gap: 14px; max-width: 820px; }
.settings section { border-top: 0; }
.empty { padding: 40px 24px; text-align: center; display: flex; flex-direction: column; gap: 12px; align-items: center; }
.toast { position: fixed; left: 50%; bottom: 24px; transform: translateX(-50%); background: #0f172a; color: #fff;
  padding: 12px 18px; border-radius: 8px; font-size: 15px; max-width: calc(100vw - 32px); z-index: 5; }
.toast.bad { background: #991b1b; }
dialog { border: 0; border-radius: 14px; padding: 24px; max-width: 420px; width: calc(100% - 32px);
  background: var(--card); color: var(--text); }
dialog::backdrop { background: rgba(15, 23, 42, .55); }
dialog p { font-size: 17px; font-weight: 600; margin-bottom: 20px; }
:host([narrow]) header, :host([narrow]) nav { padding-left: 14px; padding-right: 14px; }
:host([narrow]) main { padding: 14px 12px 28px; }
:host([narrow]) .head { top: -14px; }
:host([narrow]) .split { grid-template-columns: minmax(0, 1fr); }
:host([narrow]) .split.open > .side, :host([narrow]) .split:not(.open) > .detail { display: none; }
:host([narrow]) section, :host([narrow]) .head { padding-left: 14px; padding-right: 14px; }
`;
