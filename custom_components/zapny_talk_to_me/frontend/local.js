// What is remembered only on this screen: a phone and a tablet on the wall differ.

const POPUPS = "zapny_talk_to_me.popups";
const AVAILABLE = "zapny_talk_to_me.only_available";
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
export const onlyAvailable = () => read(AVAILABLE) === "on";
export const showOnlyAvailable = (only) => write(AVAILABLE, only ? "on" : "off");
export const allowPopups = (allow) => write(POPUPS, allow ? "on" : "off");
export const allowNavigate = (allow) => write(NAVIGATE, allow ? "on" : "off");
