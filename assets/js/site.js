/* experimental-psychology.de — small, dependency-free enhancements.
   Everything works without JavaScript; this file adds navigation state,
   the publication search/filter and copy buttons. */
(function () {
  'use strict';
  var doc = document;

  /* ------------------------------------------------------------ navigation */
  var nav = doc.getElementById('nav');
  var toggle = nav && nav.querySelector('.nav-toggle');
  function onScroll() { if (nav) nav.classList.toggle('is-scrolled', window.scrollY > 8); }
  window.addEventListener('scroll', onScroll, { passive: true });
  onScroll();
  if (toggle) {
    toggle.addEventListener('click', function () {
      var open = nav.classList.toggle('is-open');
      toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
      toggle.textContent = open ? 'Close' : 'Menu';
    });
    nav.querySelectorAll('.nav-links a').forEach(function (a) {
      a.addEventListener('click', function () {
        nav.classList.remove('is-open');
        toggle.setAttribute('aria-expanded', 'false');
        toggle.textContent = 'Menu';
      });
    });
  }
  if ('IntersectionObserver' in window) {
    var links = {};
    doc.querySelectorAll('.nav-links a[href^="#"]').forEach(function (a) { links[a.getAttribute('href').slice(1)] = a; });
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        var a = links[e.target.id];
        if (!a) return;
        if (e.isIntersecting) {
          Object.keys(links).forEach(function (k) { links[k].removeAttribute('aria-current'); });
          a.setAttribute('aria-current', 'true');
        }
      });
    }, { rootMargin: '-45% 0px -50% 0px' });
    Object.keys(links).forEach(function (id) { var s = doc.getElementById(id); if (s) io.observe(s); });
  }

  /* ------------------------------------------------------------ publications */
  var explorer = doc.getElementById('explorer');
  if (explorer) {
    var tools = explorer.querySelector('.explorer-tools');
    var list = explorer.querySelector('.pub-list');
    var input = doc.getElementById('q');
    var clear = explorer.querySelector('.search .clear');
    var status = explorer.querySelector('.explorer-status');
    var moreWrap = explorer.querySelector('.more');
    var moreBtn = doc.getElementById('more-pubs');
    var catChips = Array.prototype.slice.call(explorer.querySelectorAll('.chip[data-cat]'));
    var themeChips = Array.prototype.slice.call(explorer.querySelectorAll('.chip[data-theme]'));
    var initial = parseInt(list.getAttribute('data-initial'), 10) || 40;
    var labels = {};
    catChips.forEach(function (c) { labels[c.getAttribute('data-cat')] = c.firstChild.textContent.trim(); });

    var norm = function (s) {
      return (s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
    };
    var items = Array.prototype.map.call(list.querySelectorAll('.pub'), function (el) {
      return {
        el: el,
        group: el.closest('.year-group'),
        cat: el.getAttribute('data-cat'),
        themes: (el.getAttribute('data-themes') || '').split(' '),
        text: norm(el.textContent + ' ' + (el.closest('.year-group').getAttribute('aria-label') || ''))
      };
    });
    var groups = Array.prototype.slice.call(list.querySelectorAll('.year-group'));
    var state = { cat: catChips.length ? catChips[0].getAttribute('data-cat') : 'all', theme: '', q: '', expanded: false };

    function matches(it, ignoreCat) {
      if (!ignoreCat && state.cat !== 'all' && it.cat !== state.cat) return false;
      if (state.theme && it.themes.indexOf(state.theme) < 0) return false;
      if (state.q) {
        var terms = state.q.split(/\s+/);
        for (var i = 0; i < terms.length; i++) if (terms[i] && it.text.indexOf(terms[i]) < 0) return false;
      }
      return true;
    }

    function apply() {
      var shown = 0, total = 0, perCat = {}, all = 0;
      items.forEach(function (it) {
        if (matches(it, true)) { perCat[it.cat] = (perCat[it.cat] || 0) + 1; all++; }
        var ok = matches(it, false);
        if (ok) total++;
        var visible = ok && (state.expanded || state.q || shown < initial);
        if (visible) shown++;
        it.el.hidden = !visible;
      });
      groups.forEach(function (g) { g.hidden = !g.querySelector('.pub:not([hidden])'); });
      catChips.forEach(function (c) {
        var k = c.getAttribute('data-cat');
        var n = k === 'all' ? all : (perCat[k] || 0);
        c.querySelector('.n').textContent = n;
        c.disabled = n === 0 && k !== state.cat;
        c.setAttribute('aria-pressed', k === state.cat ? 'true' : 'false');
      });
      themeChips.forEach(function (c) { c.setAttribute('aria-pressed', c.getAttribute('data-theme') === state.theme ? 'true' : 'false'); });
      var what = state.cat === 'all' ? 'publications' : (labels[state.cat] || '').toLowerCase();
      var msg;
      if (total === 0) {
        msg = all ? 'No ' + what + ' match. ' + all + ' in other types; choose “All”.' : 'Nothing matches. Try fewer or different words.';
      } else if (shown < total) {
        msg = 'Showing ' + shown + ' of ' + total + ' ' + what + '.';
      } else {
        msg = total + ' ' + what + (state.q ? ' match “' + input.value.trim() + '”.' : '.');
      }
      status.textContent = msg;
      moreWrap.hidden = shown >= total;
      if (moreBtn) moreBtn.textContent = 'Show all ' + total;
      clear.hidden = !state.q;
    }

    var timer;
    input.addEventListener('input', function () {
      clearTimeout(timer);
      timer = setTimeout(function () { state.q = norm(input.value.trim()); apply(); }, 120);
    });
    input.addEventListener('keydown', function (e) { if (e.key === 'Escape') { input.value = ''; state.q = ''; apply(); } });
    clear.addEventListener('click', function () { input.value = ''; state.q = ''; apply(); input.focus(); });
    catChips.forEach(function (c) {
      c.addEventListener('click', function () { state.cat = c.getAttribute('data-cat'); state.expanded = false; apply(); });
    });
    themeChips.forEach(function (c) {
      c.addEventListener('click', function () { state.theme = c.getAttribute('data-theme'); state.expanded = false; apply(); });
    });
    if (moreBtn) moreBtn.addEventListener('click', function () { state.expanded = true; apply(); });
    doc.querySelectorAll('.theme-link button[data-theme]').forEach(function (b) {
      b.addEventListener('click', function () {
        state.theme = b.getAttribute('data-theme');
        state.cat = 'articles'; state.q = ''; input.value = ''; state.expanded = false;
        apply();
        explorer.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
      });
    });
    tools.hidden = false;
    apply();
  }

  /* ------------------------------------------------------------ Kanizsa replay
     Click, tap, Enter or Space: the three discs turn out of alignment (the
     triangle disappears), pause, and turn back until the triangle emerges. */
  var kz = doc.querySelector('.kanizsa');
  if (kz && kz.animate) {
    var inducers = Array.prototype.slice.call(kz.querySelectorAll('.inducer'));
    var reduce = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : { matches: false };
    var anims = [];
    kz.classList.add('is-interactive');
    kz.setAttribute('tabindex', '0');
    kz.setAttribute('role', 'button');
    kz.setAttribute('aria-label', 'Kanizsa triangle. Activate to watch the illusory triangle emerge again.');
    kz.removeAttribute('aria-labelledby');
    var hint = doc.querySelector('.replay-hint');
    if (hint) hint.hidden = false;

    var replay = function () {
      anims.forEach(function (a) { a.cancel(); });
      anims = [];
      inducers.forEach(function (el, i) {
        el.style.animation = 'none';   // hand over from the page-load animation
        var turn = (70 + Math.random() * 220) * (Math.random() < 0.5 ? -1 : 1);
        var frames, opts;
        if (reduce.matches) {
          // no rotation: the figure breaks for a moment and is restored
          frames = [{ transform: 'rotate(' + turn + 'deg)' },
                    { transform: 'rotate(' + turn + 'deg)', offset: 0.999 },
                    { transform: 'rotate(0deg)' }];
          opts = { duration: 1300 };
        } else {
          frames = [{ transform: 'rotate(0deg)', easing: 'cubic-bezier(.5, 0, .75, 0)' },
                    { transform: 'rotate(' + turn + 'deg)', offset: 0.24 },
                    { transform: 'rotate(' + turn + 'deg)', offset: 0.36, easing: 'cubic-bezier(.16, .84, .2, 1)' },
                    { transform: 'rotate(0deg)' }];
          opts = { duration: 3200, delay: i * 130, fill: 'both' };
        }
        anims.push(el.animate(frames, opts));
      });
    };
    kz.addEventListener('click', replay);
    kz.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); replay(); }
    });
  }

  /* ------------------------------------------------------------ copy buttons */
  if (navigator.clipboard) {
    doc.querySelectorAll('button.copy[data-copy]').forEach(function (b) {
      b.hidden = false;
      var label = b.textContent;
      b.addEventListener('click', function () {
        var src = doc.getElementById(b.getAttribute('data-copy'));
        navigator.clipboard.writeText(src ? src.textContent.trim() : '').then(function () {
          b.textContent = 'Copied';
          setTimeout(function () { b.textContent = label; }, 1800);
        }).catch(function () {
          b.textContent = 'Select the text to copy';
          setTimeout(function () { b.textContent = label; }, 2400);
        });
      });
    });
  }
})();

/* ------------------------------------------------------------ chart tooltips */
(function () {
  document.querySelectorAll(".chart-plot").forEach(function (plot) {
    var tip = plot.querySelector(".chart-tip");
    var svg = plot.querySelector("svg");
    if (!tip || !svg) return;
    function show(hit) {
      var pr = plot.getBoundingClientRect(), hr = hit.getBoundingClientRect();
      var bar = hit.previousElementSibling;
      while (bar && !(bar.classList && bar.classList.contains("bar")) && bar.tagName.toLowerCase() !== "rect") bar = bar.previousElementSibling;
      var top = (bar && bar.classList && bar.classList.contains("bar")) ? bar.getBoundingClientRect().top : hr.bottom - 20;
      tip.textContent = hit.getAttribute("data-tip");
      tip.hidden = false;
      var half = tip.offsetWidth / 2, cx = hr.left + hr.width / 2 - pr.left;
      tip.style.left = Math.max(half, Math.min(pr.width - half, cx)) + "px";
      tip.style.top = (Math.min(top, hr.bottom - 20) - pr.top) + "px";
    }
    svg.querySelectorAll(".hit").forEach(function (h) {
      var t = h.querySelector("title"); if (t) { h.setAttribute("aria-label", t.textContent); t.remove(); }
      h.addEventListener("pointerenter", function () { show(h); });
      h.addEventListener("pointerleave", function () { tip.hidden = true; });
    });
  });
})();

/* ------------------------------------------------------------ collaboration map */
(function () {
  var figs = document.querySelectorAll("[data-map]");
  if (!figs.length) return;
  var list = document.querySelector(".partner-list");

  // lines grow from Bamberg once the map scrolls into view
  if ("IntersectionObserver" in window) {
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add("is-shown"); io.unobserve(e.target); } });
    }, { threshold: 0.3 });
    figs.forEach(function (f) { io.observe(f); });
  } else {
    figs.forEach(function (f) { f.classList.add("is-shown"); });
  }

  function focus(code) {
    document.querySelectorAll(".map").forEach(function (m) {
      m.classList.toggle("has-focus", !!code);
      m.querySelectorAll(".arc, .pt").forEach(function (el) { el.classList.toggle("on", !!code && el.getAttribute("data-c") === code); });
    });
    if (list) list.querySelectorAll("li").forEach(function (li) { li.classList.toggle("on", !!code && li.getAttribute("data-c") === code); });
  }

  figs.forEach(function (fig) {
    var tip = fig.querySelector(".map-tip");
    fig.querySelectorAll(".hit").forEach(function (h) {
      var t = h.querySelector("title"); if (t) { h.setAttribute("aria-label", t.textContent); t.remove(); }
      h.addEventListener("pointerenter", function () {
        var fr = fig.getBoundingClientRect(), hr = h.getBoundingClientRect();
        tip.textContent = h.getAttribute("data-tip");
        tip.hidden = false;
        var half = tip.offsetWidth / 2, cx = hr.left + hr.width / 2 - fr.left;
        tip.style.left = Math.max(half, Math.min(fr.width - half, cx)) + "px";
        tip.style.top = (hr.top + hr.height / 2 - fr.top - 4) + "px";
        focus(h.getAttribute("data-c"));
      });
      h.addEventListener("pointerleave", function () { tip.hidden = true; focus(null); });
    });
  });

  if (list) {
    list.querySelectorAll("li").forEach(function (li) {
      li.addEventListener("pointerenter", function () { focus(li.getAttribute("data-c")); });
      li.addEventListener("pointerleave", function () { focus(null); });
    });
    var btn = document.querySelector(".partner-wrap .partner-toggle");
    if (btn) btn.addEventListener("click", function () {
      var open = list.classList.toggle("is-open");
      btn.setAttribute("aria-expanded", open ? "true" : "false");
      btn.textContent = open ? "Show fewer" : btn.getAttribute("data-label") || btn.textContent;
    });
    if (btn) btn.setAttribute("data-label", btn.textContent);
  }
})();

/* ------------------------------------------------------------ network figures */
(function () {
  var figs = document.querySelectorAll("[data-net]");
  if (!figs.length) return;
  function focus(svg, id, list) {
    var nb = {};
    if (id) {
      var node = svg.querySelector('.nd[data-id="' + id + '"]');
      ((node && node.getAttribute("data-nb")) || "").split(" ").forEach(function (x) { if (x) nb[x] = 1; });
    }
    svg.classList.toggle("has-focus", !!id);
    svg.querySelectorAll(".nd").forEach(function (n) {
      var me = n.getAttribute("data-id");
      n.classList.toggle("on", !!id && me === id);
      n.classList.toggle("nb", !!id && !!nb[me]);
    });
    svg.querySelectorAll(".ed, .sp").forEach(function (e) {
      var a = e.getAttribute("data-a"), b = e.getAttribute("data-b");
      e.classList.toggle("on", !!id && (a === id || b === id));
    });
    if (list) list.querySelectorAll("li").forEach(function (li) { li.classList.toggle("on", !!id && li.getAttribute("data-id") === id); });
  }
  figs.forEach(function (fig) {
    var svg = fig.querySelector("svg.net"), tip = fig.querySelector(".net-tip");
    if (!svg || !tip) return;
    var row = fig.closest(".row"), list = row && row.querySelector("[data-net-list]");
    svg.querySelectorAll(".nd").forEach(function (n) {
      var hit = n.querySelector(".hit");
      if (hit) hit.setAttribute("aria-label", n.getAttribute("data-tip"));
      n.addEventListener("pointerenter", function () {
        var fr = fig.getBoundingClientRect(), dot = (n.querySelector(".dot") || n).getBoundingClientRect();
        tip.textContent = n.getAttribute("data-tip");
        tip.hidden = false;
        var half = tip.offsetWidth / 2, cx = dot.left + dot.width / 2 - fr.left;
        tip.style.left = Math.max(half, Math.min(fr.width - half, cx)) + "px";
        tip.style.top = (dot.top - fr.top) + "px";
        focus(svg, n.getAttribute("data-id"), list);
      });
      n.addEventListener("pointerleave", function () { tip.hidden = true; focus(svg, null, list); });
    });
    if (list) {
      list.querySelectorAll("li").forEach(function (li) {
        li.addEventListener("pointerenter", function () { focus(svg, li.getAttribute("data-id"), list); });
        li.addEventListener("pointerleave", function () { focus(svg, null, list); });
      });
      var btn = row.querySelector(".people-toggle");
      if (btn) {
        var label = btn.textContent;
        btn.addEventListener("click", function () {
          var open = list.classList.toggle("is-open");
          btn.setAttribute("aria-expanded", open ? "true" : "false");
          btn.textContent = open ? "Show fewer" : label;
        });
      }
    }
  });
})();

/* ------------------------------------------------------------ journals pie chart */
(function () {
  document.querySelectorAll("[data-pie]").forEach(function (fig) {
    var svg = fig.querySelector("svg.pie"), tip = fig.querySelector(".net-tip");
    if (!svg || !tip) return;
    var row = fig.closest(".row"), list = row && row.querySelector("[data-pie-list]");
    function focus(id) {
      svg.classList.toggle("has-focus", !!id);
      svg.querySelectorAll(".sl, .pl").forEach(function (el) { el.classList.toggle("on", !!id && el.getAttribute("data-id") === id); });
      if (list) list.querySelectorAll("li").forEach(function (li) { li.classList.toggle("on", !!id && li.getAttribute("data-id") === id); });
    }
    function place(ev) {
      var fr = fig.getBoundingClientRect();
      var half = tip.offsetWidth / 2, x = ev.clientX - fr.left;
      tip.style.left = Math.max(half, Math.min(fr.width - half, x)) + "px";
      tip.style.top = (ev.clientY - fr.top - 6) + "px";
    }
    svg.querySelectorAll(".sl").forEach(function (sl) {
      sl.setAttribute("aria-label", sl.getAttribute("data-tip"));
      sl.addEventListener("pointerenter", function (ev) {
        tip.textContent = sl.getAttribute("data-tip"); tip.hidden = false; place(ev); focus(sl.getAttribute("data-id"));
      });
      sl.addEventListener("pointermove", place);
      sl.addEventListener("pointerleave", function () { tip.hidden = true; focus(null); });
    });
    if (list) {
      list.querySelectorAll("li").forEach(function (li) {
        li.addEventListener("pointerenter", function () { focus(li.getAttribute("data-id")); });
        li.addEventListener("pointerleave", function () { focus(null); });
      });
      var btn = row.querySelector(".journal-toggle");
      if (btn) {
        var label = btn.textContent;
        btn.addEventListener("click", function () {
          var open = list.classList.toggle("is-open");
          btn.setAttribute("aria-expanded", open ? "true" : "false");
          btn.textContent = open ? "Show fewer" : label;
        });
      }
    }
  });
})();

/* ------------------------------------------------------------ ask: papers on a topic
   Ranks CCC's publications by the words a question shares with their titles,
   OpenAlex keywords and topics, and abstracts (BM25 with field weights, English
   stemming, a few German translations and synonyms from his research fields).
   Runs entirely in the browser; the question is never sent anywhere. */
(function () {
  var row = document.getElementById("ask");
  if (!row || !window.fetch || !String.prototype.normalize) return;
  row.hidden = false;
  var form = row.querySelector(".ask-form"), input = row.querySelector("#ask-q");
  var status = row.querySelector(".ask-status"), list = row.querySelector(".ask-results");
  var moreP = row.querySelector(".ask-more"), moreBtn = moreP.querySelector("button");
  var STEP = 8, MAX = 30, YEAR = new Date().getFullYear();
  var index = null, pending = null, hits = [], shown = 0, lastQ = null, timer = 0;

  /* ---- words ---- */
  function fold(s) {
    return String(s || "").toLowerCase().replace(/ä/g, "ae").replace(/ö/g, "oe").replace(/ü/g, "ue")
      .replace(/ß/g, "ss").normalize("NFD").replace(/[̀-ͯ]/g, "");
  }
  var SPELL = {};
  ("colour:color colours:colors behaviour:behavior behavioural:behavioral flavour:flavor flavours:flavors " +
   "favour:favor favourite:favorite humour:humor labour:labor honour:honor neighbour:neighbor centre:center " +
   "theatre:theater grey:gray analyse:analyze analysed:analyzed programme:program recognise:recognize " +
   "recognised:recognized recognising:recognizing realise:realize organise:organize organisation:organization " +
   "categorise:categorize categorisation:categorization characterise:characterize generalise:generalize " +
   "visualise:visualize visualisation:visualization emphasise:emphasize optimise:optimize minimise:minimize " +
   "maximise:maximize standardise:standardize modelling:modeling labelling:labeling judgement:judgment " +
   "judgements:judgments ageing:aging aesthetic:aesthetic esthetic:aesthetic esthetics:aesthetics"
  ).split(" ").forEach(function (p) { p = p.split(":"); SPELL[p[0]] = p[1]; });

  var STOP = {};
  ("a about above after again against all also am an and any are as at be because been before being below " +
   "between both but by can cannot could did do does doing done down during each either etc few for from " +
   "further get gets getting got had has have having he her here hers him himself his how however i if in " +
   "into is it its itself just let me more most my myself no nor not now of off on once only or other others " +
   "our ours out over own per perhaps rather same she should so some such than that the their theirs them " +
   "then there these they this those though through thus to too under until up upon us very via was we were " +
   "what whatever when where whether which while who whom whose why will with within without would you your " +
   "yours make makes made interested know knowing tell show find finding look looking search searching want " +
   "wants wanted wish need needs please give recommend recommended recommendation recommendations suggest " +
   "something anything thing things topic topics field fields area areas kind kinds sort lot lots much many " +
   "maybe really actually particular particularly specific specifically regarding concerning paper papers " +
   "article articles publication publications publish published research researcher researchers study studies " +
   "studied work works working read way ways ccc carbon claus christian prof professor dr " +
   "aber alle allem allen aller alles als also am an andere anderen auch auf aus bei beim bin bis bist bitte da " +
   "damit dann das dass daß dein deine dem den denn der des dich die dies diese diesem diesen dieser dieses dir " +
   "doch dort du durch ein eine einem einen einer eines er es etwas euch für gegen gibt habe haben hat hatte " +
   "hier ich ihm ihn ihr ihre im ins ist ja jede jedem jeden jeder jedes kann kein keine können man mehr mein " +
   "meine mich mir mit möchte muss nach nicht nichts noch nur ob oder ohne sehr sein seine sich sie sind " +
   "solche über um und uns unser unter viel vom von vor war waren warum was weil welche welchem welchen " +
   "welcher welches wenn wer werden wie wieso weshalb wir wird wo wollen würde zu zum zur zwischen interessiere " +
   "interessiert interessieren interesse gerne gern wissen lesen studie studien forschung thema themen arbeiten mal"
  ).split(" ").forEach(function (w) { STOP[fold(w)] = 1; });

  /* Porter stemmer (M. F. Porter, 1980) */
  var stem = (function () {
    var s2 = { ational: "ate", tional: "tion", enci: "ence", anci: "ance", izer: "ize", bli: "ble", alli: "al",
      entli: "ent", eli: "e", ousli: "ous", ization: "ize", ation: "ate", ator: "ate", alism: "al",
      iveness: "ive", fulness: "ful", ousness: "ous", aliti: "al", iviti: "ive", biliti: "ble", logi: "log" };
    var s3 = { icate: "ic", ative: "", alize: "al", iciti: "ic", ical: "ic", ful: "", ness: "" };
    var c = "[^aeiou]", v = "[aeiouy]", C = c + "[^aeiouy]*", V = v + "[aeiou]*";
    var mgr0 = new RegExp("^(" + C + ")?" + V + C), meq1 = new RegExp("^(" + C + ")?" + V + C + "(" + V + ")?$");
    var mgr1 = new RegExp("^(" + C + ")?" + V + C + V + C), sv = new RegExp("^(" + C + ")?" + v);
    var cvc = new RegExp("^" + C + v + "[^aeiouwxy]$");
    var memo = {};
    return function (w) {
      if (w.length < 3) return w;
      if (memo[w]) return memo[w];
      var orig = w, fp, st, re, y = w.charAt(0) === "y";
      if (y) w = "Y" + w.slice(1);
      if (/^(.+?)(ss|i)es$/.test(w)) w = w.replace(/^(.+?)(ss|i)es$/, "$1$2");
      else if (/^(.+?)([^s])s$/.test(w)) w = w.replace(/^(.+?)([^s])s$/, "$1$2");
      if ((fp = /^(.+?)eed$/.exec(w))) { if (mgr0.test(fp[1])) w = w.slice(0, -1); }
      else if ((fp = /^(.+?)(ed|ing)$/.exec(w)) && sv.test(fp[1])) {
        w = fp[1];
        if (/(at|bl|iz)$/.test(w)) w += "e";
        else if (/([^aeiouylsz])\1$/.test(w)) w = w.slice(0, -1);
        else if (cvc.test(w)) w += "e";
      }
      if ((fp = /^(.+?)y$/.exec(w)) && sv.test(fp[1])) w = fp[1] + "i";
      re = /^(.+?)(ational|tional|enci|anci|izer|bli|alli|entli|eli|ousli|ization|ation|ator|alism|iveness|fulness|ousness|aliti|iviti|biliti|logi)$/;
      if ((fp = re.exec(w)) && mgr0.test(fp[1])) w = fp[1] + s2[fp[2]];
      re = /^(.+?)(icate|ative|alize|iciti|ical|ful|ness)$/;
      if ((fp = re.exec(w)) && mgr0.test(fp[1])) w = fp[1] + s3[fp[2]];
      re = /^(.+?)(al|ance|ence|er|ic|able|ible|ant|ement|ment|ent|ou|ism|ate|iti|ous|ive|ize)$/;
      if ((fp = re.exec(w))) { if (mgr1.test(fp[1])) w = fp[1]; }
      else if ((fp = /^(.+?)(s|t)(ion)$/.exec(w))) { st = fp[1] + fp[2]; if (mgr1.test(st)) w = st; }
      if ((fp = /^(.+?)e$/.exec(w))) {
        st = fp[1];
        if (mgr1.test(st) || (meq1.test(st) && !cvc.test(st))) w = st;
      }
      if (/ll$/.test(w) && mgr1.test(w)) w = w.slice(0, -1);
      if (y) w = "y" + w.slice(1);
      return (memo[orig] = w);
    };
  })();

  function tokens(s) {
    var out = [], raw = fold(s).split(/[^a-z0-9]+/);
    for (var i = 0; i < raw.length; i++) if (raw[i]) out.push(SPELL[raw[i]] || raw[i]);
    return out;
  }
  function terms(s) {        // content words of a text, stemmed, in order
    var out = [], t = tokens(s);
    for (var i = 0; i < t.length; i++) {
      var w = t[i];
      if (w.length < 2 || STOP[w] || /^\d+$/.test(w)) continue;
      out.push(stem(w));
    }
    return out;
  }

  /* related words: [weight, words that belong together] */
  var RELATED = [
    [.9, "perception perceive perceived perceptual percept"], [.9, "recognition recognize recognizing"],
    [.9, "face faces facial"], [.9, "illusion illusions illusory"], [.9, "conspiracy conspiracies conspiratorial conspiracist"],
    [.8, "art arts artwork artworks artistic artist artists painting paintings"], [.85, "innovation innovative innovativeness novelty novel"],
    [.9, "attractiveness attractive attraction"], [.9, "emotion emotions emotional"], [.9, "symmetry symmetrical"],
    [.9, "expertise expert experts"], [.85, "haptic haptics tactile touch"], [.85, "auditory sound sounds acoustic"],
    [.9, "music musical"], [.9, "car cars automotive automobile vehicle vehicles"], [.85, "map maps mapping cartography cartographic"],
    [.85, "typography typeface typefaces font fonts"], [.85, "taste gustatory flavor flavors"], [.8, "food foods eating"],
    [.9, "child children kids"], [.85, "teaching education educational learning students"], [.9, "statistics statistical"],
    [.85, "memory memories remember"], [.9, "attention attentional"], [.9, "museum museums gallery exhibition"],
    [.9, "pandemic covid coronavirus corona"], [.85, "misinformation disinformation"], [.85, "belief beliefs believe"],
    [.9, "prosopagnosia prosopagnosic"], [.9, "shape shapes"], [.85, "space spatial"], [.9, "stutter stuttering"],
    [.9, "creativity creative"], [.85, "familiarity familiar exposure"], [.9, "ambiguity ambiguous"],
    [.85, "eye eyes gaze"], [.6, "beauty beautiful aesthetic aesthetics attractiveness liking appreciation preference"],
    [.6, "design product products"], [.6, "innovation creativity"], [.55, "emotion affect expression"]
  ];
  /* German -> English (for the word search and, as a gloss, for the language model) */
  var TRANS = [
    ["gesicht gesichter", "face"], ["gesichtsblindheit prosopagnosie", "prosopagnosia"], ["wahrnehmung wahrnehmen", "perception"],
    ["kunst kunstwerk kunstwerke malerei gemaelde", "art painting"], ["schoenheit schoen", "beauty"], ["aesthetik aesthetisch", "aesthetic"],
    ["gefallen gefaellt", "liking preference"], ["auto autos fahrzeug fahrzeuge", "car vehicle"], ["maske masken", "mask"],
    ["gefuehl gefuehle emotionen", "emotion"], ["verschwoerung verschwoerungen verschwoerungstheorie verschwoerungstheorien", "conspiracy"],
    ["taeuschung taeuschungen", "illusion"], ["mond", "moon"], ["musik", "music"], ["klang geraeusch geraeusche", "sound"],
    ["geschmack schmecken", "taste"], ["essen lebensmittel nahrung", "food"], ["bier", "beer"], ["wein", "wine"],
    ["neuheit innovationen", "innovation novelty"], ["kreativitaet kreativ", "creativity"], ["farbe farben", "color"],
    ["tasten tastsinn haptik", "haptic touch"], ["karte karten landkarte", "map"], ["raum raeumlich", "space"],
    ["gedaechtnis erinnerung", "memory"], ["aufmerksamkeit", "attention"], ["erkennen erkennung", "recognition"],
    ["kinder kind", "children"], ["stottern", "stuttering"], ["sprache", "language"], ["schrift schriftart", "typography font"],
    ["lehre lernen studierende", "teaching learning"], ["statistik", "statistics"], ["nachhaltigkeit nachhaltig", "sustainability"],
    ["bewegung", "motion"], ["mode kleidung", "fashion clothing"], ["werbung", "advertising"], ["museen ausstellung", "museum exhibition"],
    ["glaube glauben", "belief"], ["entscheidung entscheidungen", "decision"], ["menschen mensch", "people"], ["wissenschaft", "science"]
  ];
  var PHRASES = [["face blindness", "prosopagnosia"], ["fake news", "misinformation"]];   // two words, one meaning
  var REL = {}, PHR = [], GLOSS = {};
  function relate(st, w) {
    st.forEach(function (a) {
      st.forEach(function (b) {
        if (a === b) return;
        var list = REL[a] || (REL[a] = {});
        list[b] = Math.max(list[b] || 0, w);
      });
    });
  }
  RELATED.forEach(function (g) { relate(terms(g[1]), g[0]); });
  TRANS.forEach(function (t) {
    relate(terms(t[0] + " " + t[1]), 0.9);
    terms(t[0]).forEach(function (s) { GLOSS[s] = t[1]; });
  });
  PHRASES.forEach(function (p) { PHR.push([terms(p[0]), terms(p[1])]); });

  /* ---- index ---- */
  function count(list) { var m = {}; for (var i = 0; i < list.length; i++) m[list[i]] = (m[list[i]] || 0) + 1; return m; }
  function prep(data) {
    var docs = data.docs || [], df = {}, sum = 0;
    docs.forEach(function (d) {
      var t = terms(d.t), k = terms(d.k), w = terms(d.w), v = terms(d.v);
      d._seq = t;
      d._f = { t: count(t), k: count(k), w: count(w), v: count(v) };
      d._len = 3 * t.length + 2 * k.length + w.length + 0.5 * v.length;
      sum += d._len;
      var seen = {};
      [t, k, w, v].forEach(function (l) { l.forEach(function (x) { if (!seen[x]) { seen[x] = 1; df[x] = (df[x] || 0) + 1; } }); });
    });
    index = { docs: docs, df: df, n: docs.length, avg: sum / Math.max(1, docs.length), vocab: Object.keys(df), ai: data.ai || null };
  }
  function idf(t) {           // rare words tell more about a topic than common ones
    var n = index.df[t] || 0;
    return Math.pow(Math.log(1 + (index.n - n + 0.5) / (n + 0.5)), 1.3);
  }

  /* ---- question -> groups of weighted stems ---- */
  function parse(q) {
    var raw = tokens(q), groups = [], seen = {};
    for (var i = 0; i < raw.length; i++) {
      var w = raw[i];
      if (w === "like" && i > 0 && /^(would|d|i)$/.test(raw[i - 1]) && raw[i + 1] === "to") continue;
      if (w.length < 2 || STOP[w] || /^\d+$/.test(w)) continue;
      var s = stem(w);
      if (seen[s]) continue;
      seen[s] = 1;
      groups.push({ word: w, stem: s, terms: {} });
    }
    for (var k = 0; k + 1 < groups.length; k++) {          // "face blindness" means prosopagnosia
      PHR.forEach(function (p) {
        if (groups[k + 1] && groups[k].stem === p[0][0] && groups[k + 1].stem === p[0][1]) {
          groups.splice(k, 2, { word: groups[k].word + " " + groups[k + 1].word, stem: p[1][0], terms: {} });
          groups[k].terms[p[0][0]] = 0.3;
        }
      });
    }
    groups.forEach(function (g) {
      for (var t in g.terms) if (!index.df[t]) delete g.terms[t];
      if (index.df[g.stem]) g.terms[g.stem] = 1;
      var rel = REL[g.stem] || {};
      for (var b in rel) if (index.df[b]) g.terms[b] = Math.max(g.terms[b] || 0, rel[b]);
      if (!Object.keys(g.terms).length && g.stem.length >= 4) {      // unknown word: try longer forms
        var n = 0;
        for (var j = 0; j < index.vocab.length && n < 8; j++)
          if (index.vocab[j].indexOf(g.stem) === 0) { g.terms[index.vocab[j]] = 0.7; n++; }
      }
      g.weight = 0;
      for (var t2 in g.terms) g.weight = Math.max(g.weight, g.terms[t2] * idf(t2));
    });
    return groups;
  }

  function search(q) {
    var all = parse(q), groups = all.filter(function (g) { return g.weight > 0; });
    if (!groups.length) return { words: all, hits: [], all: [], full: true };
    var k1 = 1.2, b = 0.45, out = [], total = 0, best = 0;
    groups.forEach(function (g) { total += g.weight; });
    index.docs.forEach(function (d, di) {
      var s = 0, cover = 0, strong = 0, hit = [], f = d._f, lnorm = k1 * (1 - b + b * d._len / index.avg);
      groups.forEach(function (g) {
        var top = 0, sum = 0, inTitle = false;
        for (var t in g.terms) {
          var tf = 3 * (f.t[t] || 0) + 2 * (f.k[t] || 0) + (f.w[t] || 0) + 0.5 * (f.v[t] || 0);
          if (!tf) continue;
          if (f.t[t] || f.k[t]) inTitle = true;
          var x = g.terms[t] * idf(t) * tf * (k1 + 1) / (tf + lnorm);
          sum += x; if (x > top) top = x;
        }
        if (top) { s += top + 0.3 * (sum - top); cover += g.weight; hit.push(g); if (inTitle) strong += g.weight; }
      });
      if (!s) return;
      for (var i = 0; i + 1 < groups.length; i++) {       // words that stand together in the title
        var a = groups[i].stem, c = groups[i + 1].stem, seq = d._seq;
        for (var j = 0; j + 1 < seq.length; j++)
          if (seq[j] === a && seq[j + 1] === c) { s += 0.5 * (idf(a) + idf(c)); break; }
      }
      s *= 0.35 + 0.65 * cover / total;                   // covering the rare, telling words counts most
      s *= 1 + 0.06 * Math.log(1 + (d.c || 0));          // a slight preference for well-cited papers
      out.push([s, di, cover / total, hit, strong / total]);    // [4]: share found in title or keywords
    });
    out.sort(function (x, y) { return y[0] - x[0]; });
    if (!out.length) return { words: groups, hits: [], all: [], full: true };
    var lead = out[0], used = groups.filter(function (g) { return lead[3].indexOf(g) >= 0; }), all = out.slice();
    out = out.filter(function (x) { return x[0] >= 0.25 * lead[0]; }).slice(0, MAX);
    var strongFull = all.some(function (x) { return x[4] >= 0.6; });
    return { words: lead[2] >= 0.6 ? used : groups, hits: out, all: all, full: lead[2] >= 0.6, strongFull: strongFull };
  }

  /* ---- results ---- */
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function link(href, text) { var a = el("a", null, text); a.href = href; return a; }
  function rate(c, y) {
    var r = c / Math.max(1, YEAR - y + 1);
    return r >= 10 ? String(Math.round(r)) : (Math.round(r * 10) / 10).toLocaleString("en");
  }
  function item(d) {
    var li = el("li", "pub ask-hit"), p = el("p", "pub-title");
    p.appendChild(d.u ? link(d.u, d.t) : document.createTextNode(d.t));
    li.appendChild(p);
    if (d.a && d.a.length) {
      p = el("p", "pub-authors");
      var names = d.a.slice(), etal = names[names.length - 1] === "et al.";
      if (etal) names.pop();
      names.forEach(function (n, i) {
        if (i) p.appendChild(document.createTextNode(i === names.length - 1 && !etal ? " & " : ", "));
        p.appendChild(/^Carbon,/.test(n) ? el("span", "me", n) : document.createTextNode(n));
      });
      p.appendChild(document.createTextNode((etal ? " et al." : "") + " (" + (d.y || d.s || "n.d.") + ")"));
      li.appendChild(p);
    }
    p = el("p", "pub-venue");
    if (d.ty !== "Journal article") p.appendChild(document.createTextNode(d.ty + (d.v ? ", " : "")));
    if (d.v) p.appendChild(el("i", null, d.v));
    li.appendChild(p);
    var data = el("p", "ask-data"), part;
    if (d.c != null) {
      part = el("span"); part.appendChild(el("span", "k", "Citations")); part.appendChild(document.createTextNode(String(d.c)));
      if (d.c > 0 && d.y) part.appendChild(el("span", "r", ", " + rate(d.c, d.y) + " a year"));
      data.appendChild(part);
    }
    if (d.oa === 1 || d.oa === 0) {
      part = el("span"); part.appendChild(el("span", "k", "Open access"));
      part.appendChild(d.oa === 1 && d.o ? link(d.o, "yes") : el("span", d.oa ? null : "no", d.oa ? "yes" : "no"));
      data.appendChild(part);
    }
    if (d.d) {
      part = el("span"); part.appendChild(el("span", "k", "DOI")); part.appendChild(link("https://doi.org/" + d.d, d.d));
      data.appendChild(part);
    }
    if (data.childNodes.length) li.appendChild(data);
    return li;
  }
  function render(reset) {
    if (reset) { list.textContent = ""; shown = 0; }
    var end = Math.min(hits.length, shown + STEP), frag = document.createDocumentFragment();
    for (var i = shown; i < end; i++) frag.appendChild(item(index.docs[hits[i][1]]));
    list.appendChild(frag);
    shown = end;
    moreP.hidden = shown >= hits.length;
  }
  function say(parts) {          // parts: strings, or [text] for emphasis
    status.textContent = "";
    parts.forEach(function (x) { status.appendChild(typeof x === "string" ? document.createTextNode(x) : el("b", null, x[0])); });
  }
  function wordsOf(r, join) {
    var words = [];
    r.words.forEach(function (g, i) { if (i) words.push(i === r.words.length - 1 ? join : ", "); words.push([g.word]); });
    return words;
  }
  function howMany(n) { return n === 1 ? "One paper" : n + (n === MAX ? " best papers" : " papers"); }
  function show(q) {
    var r = search(q), aiOn = aiUsable() && AI.state !== "failed";
    hits = r.hits;
    render(true);
    if (!r.words.length) { say(["Please describe a topic in a few words, for example faces, art, design or illusions."]); }
    else if (!hits.length && !aiOn) { say(["No publication matches these words. Try other or fewer words, for example faces, art, design or illusions."]); }
    else if (!hits.length) { say(["Looking for papers close in meaning…"]); }
    else if (r.full || r.words.length < 2) { say([howMany(hits.length), " on "].concat(wordsOf(r, " and "), [", best match first."])); }
    else { say(["No paper covers your whole question. These share some of its words: "].concat(wordsOf(r, " or "), [", best match first."])); }
    if (!r.words.length || !aiOn) return;
    if (AI.state === "ready") refine(q, r);
    else if (AI.state !== "failed" && (AI.state === "loading" || !thrifty())) aiStart().then(function () { if (q === lastQ) refine(q, r); }, function () {
      if (q === lastQ && !hits.length) say(["No publication matches these words. Try other or fewer words, for example faces, art, design or illusions."]);
    });
    else if (AI.state !== "failed") offer(q, r);
  }
  function refine(q, r) {
    embed(q).then(function (qv) {
      if (q !== lastQ) return;
      var b = blend(r, similarities(qv), german(q));
      hits = b.hits;
      render(true);
      if (!hits.length) { say(["No publication matches your question. Try other words, for example faces, art, design or illusions."]); return; }
      var parts = b.close ? [howMany(hits.length), ", best match first, ranked by meaning"]
                          : ["No paper is a close match. These come closest, ranked by meaning"];
      if (r.words.length && r.all.length) parts = parts.concat([" and by the words "], wordsOf(r, r.full ? " and " : " or "));
      say(parts.concat(["."]));
    }).catch(function (e) { if (window.console) console.warn("ask: language model", e); });
  }

  /* ---- language model: all-MiniLM-L6-v2 (int8 ONNX) in the browser ---------
     Papers were embedded with the same files when the site was built; here only
     the question is embedded. Everything stays on this computer. */
  var AI = { state: "", promise: null, ort: null, sess: null, vocab: null, vec: null, scale: null, dim: 384 };
  var aiNote = row.querySelector(".ask-ai"), reP, reC, reMn;
  try { reP = new RegExp("\\p{P}", "u"); reC = new RegExp("\\p{C}", "u"); reMn = new RegExp("\\p{Mn}", "gu"); } catch (e) { reP = null; }
  function aiUsable() {
    return !!(index && index.ai && reP && window.WebAssembly && window.BigInt64Array && window.DecompressionStream && window.Blob);
  }
  function thrifty() {
    var c = navigator.connection;
    return !!(c && (c.saveData || /2g/.test(c.effectiveType || "")));
  }
  function note(text, button) {
    if (!aiNote) return;
    aiNote.textContent = text || "";
    if (button) aiNote.appendChild(button);
    aiNote.hidden = !text && !button;
  }
  function offer(q, r) {
    var b = el("button", null, "Use the language model (" + mb(index.ai.bytes) + ")");
    b.type = "button";
    b.addEventListener("click", function () { aiStart().then(function () { if (lastQ) refine(lastQ, search(lastQ)); }, function () {}); });
    note("Your connection looks slow, so results are ranked by words only. ", b);
  }
  function mb(n) { return Math.round(n / 1e6) + " MB"; }
  function readAll(resp, tick) {
    if (!resp.body || !resp.body.getReader) return resp.arrayBuffer().then(function (b) { tick(b.byteLength); return b; });
    var reader = resp.body.getReader(), parts = [], size = 0;
    function pump() {
      return reader.read().then(function (x) {
        if (x.done) {
          var out = new Uint8Array(size), o = 0;
          parts.forEach(function (p) { out.set(p, o); o += p.length; });
          return out.buffer;
        }
        parts.push(x.value); size += x.value.length; tick(x.value.length);
        return pump();
      });
    }
    return pump();
  }
  function bytes(url, tick) {                   // from the browser's cache after the first visit
    function net() { return fetch(url).then(function (r) { if (!r.ok) throw new Error(url + " " + r.status); return r; }); }
    var got = window.caches ? caches.open("ccc-ask-model").then(function (c) {
      return c.match(url).then(function (hit) {
        return hit || net().then(function (r) { c.put(url, r.clone()).catch(function () {}); return r; });
      });
    }).catch(net) : net();
    return got.then(function (r) { return readAll(r, tick); }).then(function (buf) {
      var b = new Uint8Array(buf);
      if (b[0] !== 0x1f || b[1] !== 0x8b) return buf;          // already unpacked
      return new Response(new Blob([buf]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer();
    });
  }
  function ortModule(url) {
    return new Promise(function (ok, fail) {
      if (window.cccOrt) return ok(window.cccOrt);
      var t = setTimeout(function () { fail(new Error("runtime did not load")); }, 60000);
      window.addEventListener("ccc-ort", function () { clearTimeout(t); ok(window.cccOrt); }, { once: true });
      var s = document.createElement("script");
      s.type = "module"; s.src = url;
      s.onerror = function () { clearTimeout(t); fail(new Error("runtime did not load")); };
      document.head.appendChild(s);
    });
  }
  function aiStart() {
    if (AI.promise) return AI.promise;
    var A = index.ai, got = 0, shown = -1;
    AI.state = "loading";
    function tick(n) {
      got += n;
      if (AI.state !== "loading") return;
      var pct = Math.min(99, Math.floor(100 * got / A.bytes));
      if (pct !== shown) { shown = pct; note("Loading the language model (" + mb(A.bytes) + ", only once): " + pct + " %"); }
    }
    tick(0);
    AI.promise = Promise.all([
      ortModule(A.ort), bytes(A.wasm, tick), bytes(A.model, tick),
      bytes(A.vocab, tick), bytes(A.vectors, tick)
    ]).then(function (x) {
      var ort = x[0];
      ort.env.wasm.numThreads = 1;
      ort.env.wasm.proxy = false;
      ort.env.wasm.wasmBinary = x[1];
      ort.env.logLevel = "error";
      var words = new TextDecoder().decode(x[3]).split("\n"), vocab = {};
      for (var i = 0; i < words.length; i++) if (words[i]) vocab[words[i].replace(/\r$/, "")] = i;
      var n = index.n, d = A.dim;
      if (x[4].byteLength !== n * 4 + n * d) throw new Error("vectors do not fit the index");
      AI.ort = ort; AI.vocab = vocab; AI.dim = d;
      AI.scale = new Float32Array(x[4], 0, n);
      AI.vec = new Int8Array(x[4], n * 4, n * d);
      return ort.InferenceSession.create(new Uint8Array(x[2]), { executionProviders: ["wasm"], graphOptimizationLevel: "all" });
    }).then(function (sess) {
      AI.sess = sess; AI.state = "ready";
      note("");
    }).catch(function (e) {
      AI.state = "failed";
      note("");
      if (window.console) console.warn("ask: language model not available", e);
      throw e;
    });
    return AI.promise;
  }

  /* BERT (uncased) word pieces, exactly as the Python side (HF tokenizers) cuts them */
  function cjk(cp) {
    return (cp >= 0x4E00 && cp <= 0x9FFF) || (cp >= 0x3400 && cp <= 0x4DBF) || (cp >= 0x20000 && cp <= 0x2A6DF) ||
      (cp >= 0x2A700 && cp <= 0x2B73F) || (cp >= 0x2B740 && cp <= 0x2B81F) || (cp >= 0x2B920 && cp <= 0x2CEAF) ||
      (cp >= 0xF900 && cp <= 0xFAFF) || (cp >= 0x2F800 && cp <= 0x2FA1F);
  }
  function space(cp) {
    return (cp >= 9 && cp <= 13) || cp === 32 || cp === 0x85 || cp === 0xA0 || cp === 0x1680 || (cp >= 0x2000 && cp <= 0x200A) ||
      cp === 0x2028 || cp === 0x2029 || cp === 0x202F || cp === 0x205F || cp === 0x3000;
  }
  function punct(ch, cp) {
    return (cp >= 33 && cp <= 47) || (cp >= 58 && cp <= 64) || (cp >= 91 && cp <= 96) || (cp >= 123 && cp <= 126) || reP.test(ch);
  }
  function pieces(text, max) {
    var clean = "", chars = Array.from(String(text));
    for (var i = 0; i < chars.length; i++) {
      var ch = chars[i], cp = ch.codePointAt(0);
      if (cp === 0 || cp === 0xFFFD) continue;
      if (space(cp)) clean += " ";
      else if (reC.test(ch)) continue;
      else if (cjk(cp)) clean += " " + ch + " ";
      else clean += ch;
    }
    clean = clean.normalize("NFD").replace(reMn, "").toLowerCase();
    var words = [], w = "";
    Array.from(clean).forEach(function (ch) {
      var cp = ch.codePointAt(0);
      if (space(cp)) { if (w) words.push(w); w = ""; }
      else if (punct(ch, cp)) { if (w) words.push(w); words.push(ch); w = ""; }
      else w += ch;
    });
    if (w) words.push(w);
    var ids = [AI.vocab["[CLS]"]], unk = AI.vocab["[UNK]"];
    for (var k = 0; k < words.length && ids.length < max - 1; k++) {
      var cs = Array.from(words[k]);
      if (cs.length > 100) { ids.push(unk); continue; }
      var start = 0, sub = [], bad = false;
      while (start < cs.length) {
        var end = cs.length, cur = null;
        while (start < end) {
          var piece = (start ? "##" : "") + cs.slice(start, end).join("");
          if (AI.vocab[piece] !== undefined) { cur = AI.vocab[piece]; break; }
          end--;
        }
        if (cur === null) { bad = true; break; }
        sub.push(cur); start = end;
      }
      if (bad) ids.push(unk);
      else for (var j = 0; j < sub.length && ids.length < max - 1; j++) ids.push(sub[j]);
    }
    ids.push(AI.vocab["[SEP]"]);
    return ids;
  }
  function german(q) {
    var t = tokens(q), n = 0;
    t.forEach(function (w) { if (/^(der|die|das|und|ist|wie|wir|nicht|ein|eine|mit|von|fuer|auf|ich|sie|es|sich|werden|warum|welche|gibt|ueber|zum|zur|im|dem|den|des)$/.test(w)) n++; });
    return n >= 2 || (n >= 1 && /[äöüß]/i.test(q));
  }
  function embed(q) {
    var text = q;
    if (german(q)) {                                 // the model reads English: add translations
      var extra = [];
      terms(q).forEach(function (s) { if (GLOSS[s]) extra.push(GLOSS[s]); });
      if (extra.length) text = extra.join(" ") + ". " + q;
    }
    var ids = pieces(text, 256), n = ids.length, T = AI.ort.Tensor;
    var a = new BigInt64Array(n), m = new BigInt64Array(n), z = new BigInt64Array(n), one = BigInt(1);
    for (var i = 0; i < n; i++) { a[i] = BigInt(ids[i]); m[i] = one; }
    return AI.sess.run({ input_ids: new T("int64", a, [1, n]), attention_mask: new T("int64", m, [1, n]),
                         token_type_ids: new T("int64", z, [1, n]) }).then(function (out) {
      var h = out.last_hidden_state.data, d = AI.dim, v = new Float32Array(d), len = 0;
      for (var t = 0; t < n; t++) for (var k = 0; k < d; k++) v[k] += h[t * d + k];
      for (var k2 = 0; k2 < d; k2++) len += v[k2] * v[k2];
      len = Math.sqrt(len) || 1;
      for (var k3 = 0; k3 < d; k3++) v[k3] /= len;
      return v;
    });
  }
  function similarities(qv) {
    var n = index.n, d = AI.dim, out = new Float32Array(n), V = AI.vec;
    for (var i = 0; i < n; i++) {
      var s = 0, o = i * d;
      for (var k = 0; k < d; k++) s += qv[k] * V[o + k];
      out[i] = s * AI.scale[i] / 127;
    }
    return out;
  }
  function blend(r, sims, de) {
    var n = sims.length, order = [];
    for (var i = 0; i < n; i++) order.push(i);
    order.sort(function (x, y) { return sims[y] - sims[x]; });
    var top = sims[order[0]], s40 = sims[order[Math.min(n - 1, 39)]], med = sims[order[n >> 1]];
    var lex = new Float32Array(n), ltop = 0;
    r.all.forEach(function (x) { lex[x[1]] = x[0]; if (x[0] > ltop) ltop = x[0]; });
    if (!ltop && top < 0.35) return { hits: [] };              // nothing close in words or meaning
    if (top < 0.3 && !r.strongFull) return { hits: [] };        // off-topic: only stray words in common
    var sure = Math.max(0.25, Math.min(1, (top - med - 0.2) / 0.25));
    var A = 0.65 * sure * (de ? 0.6 : 1), out = [];
    if (!r.strongFull) A = Math.max(A, 0.5);                    // weak word evidence: meaning has at least an equal say
    for (var j = 0; j < n; j++) {
      var sn = Math.max(0, Math.min(1, (sims[j] - s40) / Math.max(1e-6, top - s40)));
      var f = ltop ? A * sn + (1 - A) * lex[j] / ltop : sn;
      if (f > 0) out.push([f * (1 + 0.04 * Math.log(1 + (index.docs[j].c || 0))), j]);
    }
    out.sort(function (x, y) { return y[0] - x[0]; });
    var best = out.length ? out[0][0] : 0;
    return { hits: out.filter(function (x) { return x[0] >= 0.4 * best; }).slice(0, MAX), close: top >= 0.5 || (r.strongFull && top >= 0.3) };
  }

  function load() {
    if (!pending) {
      pending = fetch(row.getAttribute("data-index")).then(function (r) {
        if (!r.ok) throw new Error(r.status);
        return r.json();
      }).then(prep).catch(function (e) { pending = null; throw e; });
    }
    return pending;
  }
  function run(q, now) {
    q = (q || "").trim();
    if (q === lastQ) return;
    lastQ = q;
    if (!q) { hits = []; render(true); status.textContent = ""; return; }
    if (!index) status.textContent = "Loading the list of publications…";
    load().then(function () { if (q === lastQ) show(q); }, function () {
      status.textContent = "The list of publications could not be loaded. Please try again later.";
      lastQ = null;
    });
  }

  form.addEventListener("submit", function (e) { e.preventDefault(); clearTimeout(timer); run(input.value, true); });
  input.addEventListener("input", function () {
    clearTimeout(timer);
    var q = input.value;
    timer = setTimeout(function () { if (q.trim().length >= 3 || !q.trim()) run(q); }, 350);
  });
  input.addEventListener("focus", function () { load().catch(function () {}); }, { once: true });
  row.querySelectorAll(".ask-examples button").forEach(function (b) {
    b.addEventListener("click", function () { input.value = b.textContent.trim(); run(input.value, true); });
  });
  moreBtn.addEventListener("click", function () { render(false); });

  var start = new URLSearchParams(location.search).get("ask");       // shareable: ?ask=your+question
  if (start) { input.value = start; run(start, true); setTimeout(function () { row.scrollIntoView(); }, 0); }
})();
