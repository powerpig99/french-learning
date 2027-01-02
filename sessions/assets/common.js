/* Shared helpers for the hub (index.html) and every class workbook. */
(function () {
  "use strict";

  const THEME_KEY = "french_companion_theme";
  const KEY_PREFIX = "french_";

  const isObj = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
  const clone = (v) => (v === undefined ? v : JSON.parse(JSON.stringify(v)));
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

  function esc(str) {
    return String(str ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  /** Accent-, case- and punctuation-insensitive form used by every search box. */
  function fold(str) {
    return String(str ?? "")
      .toLowerCase()
      .replaceAll("œ", "oe")
      .replaceAll("æ", "ae")
      .normalize("NFD")
      .replace(/[̀-ͯ‿]/g, "")
      .replace(/[’'`]/g, " ")
      .replace(/[^\p{L}\p{N}]+/gu, " ")
      .trim();
  }

  function matches(haystackFolded, queryFolded) {
    if (!queryFolded) return true;
    if (haystackFolded.includes(queryFolded)) return true;
    return queryFolded.split(" ").every((w) => haystackFolded.includes(w));
  }

  function read(key) {
    try {
      return localStorage.getItem(key);
    } catch {
      return null;
    }
  }

  function readJSON(key) {
    try {
      const raw = read(key);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  }

  let warned = false;
  function warnStorage() {
    if (warned) return;
    warned = true;
    const el = document.createElement("div");
    el.className = "storage-warning";
    el.setAttribute("role", "alert");
    el.style.cssText =
      "position:fixed;left:50%;top:12px;transform:translateX(-50%);z-index:200;max-width:min(92vw,560px);" +
      "display:flex;gap:12px;align-items:center;padding:12px 16px;border-radius:10px;" +
      "background:#7c2d12;color:#fff;font:600 14px/1.45 -apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;" +
      "box-shadow:0 8px 24px rgba(0,0,0,.3);";
    const msg = document.createElement("span");
    msg.textContent =
      "⚠ Your progress could not be saved in this browser. Storage may be full or blocked (private browsing). Changes made now will be lost when you close this page.";
    const close = document.createElement("button");
    close.type = "button";
    close.textContent = "Dismiss";
    close.style.cssText = "background:#fff;color:#7c2d12;border:0;border-radius:6px;padding:5px 10px;font:inherit;cursor:pointer;";
    close.addEventListener("click", () => el.remove());
    el.append(msg, close);
    document.body.appendChild(el);
  }

  function write(key, value) {
    try {
      localStorage.setItem(key, value);
      return true;
    } catch {
      warnStorage();
      return false;
    }
  }

  /** Detects blocked storage up front, without leaving anything behind. */
  function probeStorage() {
    try {
      localStorage.setItem("__french_probe", "1");
      localStorage.removeItem("__french_probe");
      return true;
    } catch {
      warnStorage();
      return false;
    }
  }

  function readTheme(fallback) {
    const t = read(THEME_KEY) || fallback;
    return t === "dark" ? "dark" : "light";
  }
  const writeTheme = (t) => write(THEME_KEY, t === "dark" ? "dark" : "light");

  /**
   * Three-way merge: apply only what this tab changed (base -> local) on top of
   * what is stored now (remote), so another tab's progress survives.
   */
  function merge(base, local, remote) {
    if (same(base, local)) return clone(remote === undefined ? local : remote);
    if (Array.isArray(local) && Array.isArray(remote) && Array.isArray(base)) {
      const removed = base.filter((x) => !local.includes(x));
      const added = local.filter((x) => !base.includes(x));
      const out = remote.filter((x) => !removed.includes(x));
      added.forEach((x) => {
        if (!out.includes(x)) out.push(x);
      });
      return out;
    }
    if (isObj(local) && isObj(remote) && isObj(base)) {
      const out = {};
      new Set([...Object.keys(remote), ...Object.keys(local), ...Object.keys(base)]).forEach((k) => {
        if (k === "__proto__") return;
        if (!(k in local)) {
          if (!(k in base) || !same(base[k], remote[k])) {
            if (k in remote) out[k] = clone(remote[k]);
          }
        } else if (!(k in remote)) {
          if (!same(base[k], local[k])) out[k] = clone(local[k]);
        } else {
          out[k] = merge(base[k], local[k], remote[k]);
        }
      });
      return out;
    }
    return clone(local);
  }

  window.FrenchCommon = {
    THEME_KEY, KEY_PREFIX, isObj, clone, same, esc, fold, matches,
    read, readJSON, write, probeStorage, warnStorage, readTheme, writeTheme, merge,
  };
})();
