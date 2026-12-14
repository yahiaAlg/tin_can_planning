/* Client-side English translation of the interface (the templates are written in French).
 * Active only when window.I18N_EN is defined (base.html loads the dictionary for the English interface).
 * Translates text nodes and the placeholder / title / aria-label / alt attributes, both of the server-rendered
 * page and of what the other scripts add later (MutationObserver), plus alert/confirm/prompt messages. */
(function () {
  "use strict";
  var DICT = window.I18N_EN;
  if (!DICT) return;

  function norm(s) { return s.replace(/\u2019/g, "'").replace(/\s+/g, " ").trim(); }

  function flip(s, up) { return s.charAt(0)[up ? "toUpperCase" : "toLowerCase"]() + s.slice(1); }
  var exact = Object.create(null), lower = Object.create(null), phrases = [];
  Object.keys(DICT).forEach(function (k) { exact[norm(k)] = DICT[k]; });
  // also match a phrase whose first letter has the other case (mid-sentence "Émis" -> "émis")
  Object.keys(exact).forEach(function (nk) {
    var f = nk.charAt(0), up = f !== f.toUpperCase() ? true : false;
    var alt = flip(nk, up);
    if (alt !== nk && exact[alt] === undefined) exact[alt] = flip(exact[nk], up);
  });
  Object.keys(exact).forEach(function (nk) {
    lower[nk.toLowerCase()] = exact[nk];
    if (nk.length >= 3 && /[A-Za-z\u00C0-\u00FF]/.test(nk)) phrases.push(nk);
  });
  phrases.sort(function (a, b) { return b.length - a.length; });
  var esc = function (s) { return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); };
  var phraseRe = phrases.length
    ? new RegExp("(?<![\\p{L}\\p{N}])(?:" + phrases.map(esc).join("|") + ")(?![\\p{L}\\p{N}])", "gu") : null;
  var cache = new Map();
  var LEFTOVER = /[\u00E0\u00E2\u00E7\u00E9\u00E8\u00EA\u00EB\u00EE\u00EF\u00F4\u00FB\u00F9\u00FC\u00C0\u00C9\u00C8\u00CA\u0153]/;  // French diacritics never occur in the English values
  var frVocab = null;
  function frenchVocabLeft(s) {
    if (!frVocab) {  // words used by French keys that no English value uses
      var en = Object.create(null); frVocab = Object.create(null);
      Object.keys(exact).forEach(function (k) { (exact[k].toLowerCase().match(/[a-z]{3,}/g) || []).forEach(function (w) { en[w] = 1; }); });
      Object.keys(exact).forEach(function (k) { (k.toLowerCase().match(/[a-z\u00E0-\u00FF]{3,}/g) || []).forEach(function (w) { if (!en[w]) frVocab[w] = 1; }); });
    }
    return (s.toLowerCase().match(/[a-z\u00E0-\u00FF]{3,}/g) || []).some(function (w) { return frVocab[w]; });
  }
  // function words that betray a French sentence left (partly) untranslated
  var FRENCH_WORDS = /(?<![\p{L}\p{N}])(le|la|les|des|du|de|un|une|et|est|sont|pour|par|sur|avec|dans|aux|au|ou|ce|cette|ces|ne|pas|que|qui|d'|l')(?![\p{L}\p{N}])|[\p{L}]['\u2019](?=[\p{L}])|\b(d|l)'/iu;

  function translateCore(core) {
    if (cache.has(core)) return cache.get(core);
    var out = exact[core];
    if (out === undefined) {
      var l = lower[core.toLowerCase()];
      if (l !== undefined) {
        var first = core.charAt(0);
        out = first !== first.toLowerCase() ? l.charAt(0).toUpperCase() + l.slice(1) : l.charAt(0).toLowerCase() + l.slice(1);
      }
    }
    if (out === undefined && phraseRe) {
      out = core.replace(/\u2019/g, "'").replace(phraseRe, function (m) {
        return exact[m] !== undefined ? exact[m] : m;
      });
      if (out === core.replace(/\u2019/g, "'")) out = core;
      else if (FRENCH_WORDS.test(out) || LEFTOVER.test(out) || frenchVocabLeft(out)) {
        // Partly translated sentence: keep the French original rather than show a French/English mix.
        (window.I18N_MISSING = window.I18N_MISSING || {})[core] = 1;
        out = core;
      } else out = out.replace(/ ([:;?!])/g, "$1");  // English typography: no space before : ; ? !
    }
    if ((out === undefined || out === core) && /\s[\u2014\u00B7]\s/.test(core)) {
      // "A — B" / "A · B": translate each part on its own so data in one part cannot block the others
      out = core.split(/(\s[\u2014\u00B7]\s)/).map(function (part, i) { return i % 2 ? part : translateCore(part); }).join("");
    }
    if (out === undefined) out = core;
    cache.set(core, out);
    return out;
  }

  function tr(text) {
    if (!text || !/[A-Za-z\u00C0-\u00FF]/.test(text)) return text;
    var m = /^(\s*)([\s\S]*?)(\s*)$/.exec(text);
    var core = norm(m[2]);
    if (!core) return text;
    var out = translateCore(core);
    return out === core ? text : m[1] + out + m[3];
  }
  window.i18nTranslate = tr;

  var SKIP = { SCRIPT: 1, STYLE: 1, TEXTAREA: 1, NOSCRIPT: 1, CODE: 1 };
  var ATTRS = ["placeholder", "title", "aria-label", "alt", "data-confirm", "data-label-open", "data-label-close"];

  function skipped(node) {
    for (var el = node.nodeType === 1 ? node : node.parentNode; el && el.nodeType === 1; el = el.parentNode) {
      if (SKIP[el.tagName] || el.hasAttribute("data-no-i18n") || el.isContentEditable) return true;
    }
    return false;
  }

  function doText(node) {
    var t = node.nodeValue, r = tr(t);
    if (r !== t && !skipped(node)) node.nodeValue = r;
  }

  function doAttrs(el) {
    if (el.nodeType !== 1 || skipped(el)) return;
    for (var i = 0; i < ATTRS.length; i++) {
      var v = el.getAttribute(ATTRS[i]);
      if (v) { var r = tr(v); if (r !== v) el.setAttribute(ATTRS[i], r); }
    }
    if (el.tagName === "INPUT" && /^(submit|button|reset)$/.test(el.type)) {
      var val = el.getAttribute("value");
      if (val) { var rv = tr(val); if (rv !== val) el.setAttribute("value", rv); }
    }
  }

  function walk(root) {
    if (root.nodeType === 3) { doText(root); return; }
    if (root.nodeType !== 1 && root.nodeType !== 9 && root.nodeType !== 11) return;
    if (root.nodeType === 1) { if (SKIP[root.tagName]) return; doAttrs(root); }
    var w = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, null);
    var n;
    while ((n = w.nextNode())) {
      if (n.nodeType === 3) doText(n);
      else if (SKIP[n.tagName]) {
        // skip the content of script/style/textarea: jump past it
        var next = n; while (next && !next.nextSibling) next = next.parentNode;
        if (!next || next === root) break;
        w.currentNode = n.lastChild || n;
      } else doAttrs(n);
    }
  }

  function title() { var t = document.title, r = tr(t); if (r !== t) document.title = r; }

  var observer = new MutationObserver(function (list) {
    for (var i = 0; i < list.length; i++) {
      var m = list[i];
      if (m.type === "childList") { for (var j = 0; j < m.addedNodes.length; j++) walk(m.addedNodes[j]); }
      else if (m.type === "characterData") doText(m.target);
      else if (m.type === "attributes") doAttrs(m.target);
    }
    title();
  });
  observer.observe(document.documentElement, {
    childList: true, subtree: true, characterData: true,
    attributes: true, attributeFilter: ATTRS
  });

  function full() { walk(document.documentElement); title(); }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", full); else full();
  window.addEventListener("load", full);

  ["alert", "confirm", "prompt"].forEach(function (name) {
    var orig = window[name];
    window[name] = function (msg) { var a = Array.prototype.slice.call(arguments); a[0] = typeof msg === "string" ? tr(msg) : msg; return orig.apply(window, a); };
  });
})();
