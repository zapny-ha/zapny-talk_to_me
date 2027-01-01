// What is remembered only on this screen: a phone and a tablet on the wall differ.

const POPUPS = "zapny_talk_to_me.popups";
const ONLY = "zapny_talk_to_me.only_";
const SCREEN = "zapny_talk_to_me.screen";
const NAVIGATE = "zapny_talk_to_me.navigate";

function read(key) {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function write(key, value) {
  try {
    window.localStorage.setItem(key, value);
  } catch {
    // A private window; the choice lasts until it is closed.
  }
}

export const mayShowPopups = () => read(POPUPS) !== "off";
export const mayNavigate = () => read(NAVIGATE) === "on";
// "available" speakers, "active" screens
export const isOnly = (what) => read(ONLY + what) === "on";
export const setOnly = (what, only) => write(ONLY + what, only ? "on" : "off");

// A random name this browser goes by, so that an alert can pick it.
let current = null;
export function screenId() {
  current = current || read(SCREEN);
  if (!/^[a-z0-9]{8,40}$/.test(current || "")) {
    const bytes = crypto.getRandomValues(new Uint8Array(12));
    current = [...bytes].map((byte) => byte.toString(16).padStart(2, "0")).join("");
    write(SCREEN, current);
  }
  return current;
}

export function deviceName() {
  const agent = navigator.userAgent;
  const known = ["iPad", "iPhone", "Android", "Windows", "Mac", "Linux"].find((name) => agent.includes(name));
  // An iPad introduces itself as a Mac.
  return known === "Mac" && navigator.maxTouchPoints > 1 ? "iPad" : known || "Browser";
}

export const allowPopups = (allow) => write(POPUPS, allow ? "on" : "off");
export const allowNavigate = (allow) => write(NAVIGATE, allow ? "on" : "off");
