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
