// Texts of the panel and of pop-ups. They are in ../languages, one file for each
// language; the home reads its sentences from the same files.

const FOLDER = new URL("../languages/", import.meta.url);
const loaded = { en: { panel: {} } };
const waiting = {};

const short = (language) =>
  String(language || "en")
    .toLowerCase()
    .split(/[-_]/)[0];

// Read a language and English, which fills in what is missing.
export async function loadLanguage(language) {
  const load = (code) =>
    (waiting[code] ??= fetch(new URL(`${code}.json`, FOLDER))
      .then((answer) => (answer.ok ? answer.json() : null))
      .then((texts) => {
        if (texts) loaded[code] = texts;
      })
      .catch(() => {
        delete waiting[code]; // Try again next time.
      }));
  await Promise.all([load("en"), load(short(language))]);
}

export function translator(language) {
  const code = loaded[short(language)] ? short(language) : "en";
  const own = loaded[code];
  const t = (key, values = {}) =>
    (own.panel[key] ?? loaded.en.panel[key] ?? "").replace(/\{(\w+)\}/g, (all, name) =>
      name in values ? values[name] : all,
    );
  t.language = code;
  t.texts = own.grammar ? own : loaded.en;
  return t;
}

const decimal = (t, n) => String(n).replace(".", t.texts.grammar.decimal);

// "2 minutes", "30 seconds"
export function shortTime(t, seconds) {
  if (seconds < 60 || seconds % 30) return t("seconds", { n: seconds });
  const n = seconds / 60;
  if (n === 1) return t("minute", { n });
  const few = n % 1 || new Intl.PluralRules(t.language).select(n) === "few";
  return t(few && t.texts.panel.minutes_few ? "minutes_few" : "minutes", { n: decimal(t, n) });
}

// "after 10 minutes" needs another case than the rest of the panel.
export function afterTime(t, seconds) {
  if (!t.texts.panel.after_minutes || seconds < 60 || seconds % 30) return shortTime(t, seconds);
  const n = seconds / 60;
  const key = n === 1 ? "after_minute" : n % 1 ? "after_part" : "after_minutes";
  return t(key, { n: decimal(t, n) });
}

// The same words as texts.py uses, for the example under the sentence.
export function longTime(t, seconds) {
  const { units, and } = t.texts.grammar;
  const rules = new Intl.PluralRules(t.language);
  const word = (n, unit) => `${n} ${units[unit][rules.select(n)] ?? units[unit].other}`;
  const all = Math.max(1, Math.floor(seconds));
  if (all < 60) return word(all, "second");
  const minutes = Math.floor(all / 60);
  if (minutes < 60) return word(minutes, "minute");
  const hours = Math.floor(minutes / 60);
  if (hours >= 24) return word(Math.floor(hours / 24), "day");
  const rest = Math.floor((minutes % 60) / 5) * 5;
  return hours >= 3 || !rest ? word(hours, "hour") : `${word(hours, "hour")}${and}${word(rest, "minute")}`;
}
