/* Client-facing presentation (US English), laid out as Letter pages for PDF.
   Signature: every paint swatch is the Final Touch brushstroke, filled with the real color. */
(function (root) {
  'use strict';
  var F = root.FTColor, R = root.FTRecommend, Q = root.FTQuestions;
  function B() { return root.FTBrand; }

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function optLabel(qid, v) {
    var q = Q.list.filter(function (x) { return x.id === qid; })[0];
    if (!q) return v;
    var opts = typeof q.options === 'function' ? q.options({}) : q.options;
    if (opts === 'families') return F.FAMILY[v] ? F.FAMILY[v].en : v;
    var o = (opts || []).filter(function (x) { return x.v === v; })[0];
    return o ? o.en : v;
  }
  function list(qid, arr) {
    return (arr || []).map(function (v) { return optLabel(qid, v); }).join(', ');
  }
  function fmtDate(d) {
    if (!d) return '';
    var dt = new Date(d + 'T12:00:00');
    if (isNaN(dt)) return d;
    return dt.toLocaleDateString('en-US', { year: 'numeric', month: 'long', day: 'numeric' });
  }
  function cap(w) { return w.charAt(0).toUpperCase() + w.slice(1); }

  function sheenFor(surface, project) { return (R.SHEEN[surface] || {})[project === 'exterior' ? 'exterior' : 'interior'] || ''; }

  function swatch(c, surface, project, big) {
    if (!c) return '';
    var m = R.crossMatch(c);
    var sheen = sheenFor(surface, project);
    return '<div class="r-sw' + (big ? ' big' : '') + '">' +
      B().stroke(c.hex, { label: c.name }) +
      '<div class="r-sw-tx">' +
      '<div class="r-surface">' + esc(R.surfaceLabel(surface, project, 'en')) + '</div>' +
      '<div class="r-name">' + esc(c.name) + '</div>' +
      '<div class="r-code">' + esc(F.brandName(c.brand)) + ' <b>' + esc(c.code) + '</b></div>' +
      '<div class="r-meta">' + (sheen ? esc(sheen) + ' · ' : '') + 'LRV ' + Math.round(c.lrv) + (c.locator ? ' · Fan deck ' + esc(c.locator) : '') + '</div>' +
      (m ? '<div class="r-meta soft">Closest ' + (c.brand === 'BM' ? 'Sherwin-Williams' : 'Benjamin Moore') + ': ' + esc(m.c.name) + ' ' + esc(m.c.code) + '</div>' : '') +
      '</div></div>';
  }

  function header(s, logo, client) {
    return '<div class="r-head"><img src="' + esc(logo) + '" alt="' + esc(s.company) + '"><span>Color Consultation' + (client.name ? ' for ' + esc(client.name) : '') + '</span></div>';
  }
  function footer(s, n) {
    return '<div class="r-foot"><span>' + esc(s.company) + ' · ' + esc(s.phone) + ' · ' + esc(s.web) +
      (s.hic ? ' · NJ HIC #' + esc(s.hic) : '') + '</span><span>' + n + '</span></div>';
  }

  function build(p, opts) {
    var s = opts.settings, logo = opts.logo, a = p.answers, project = a.project;
    var options = opts.options; // hydrated
    var photos = (p.photos || []).filter(function (ph) { return Object.keys(ph.renders || {}).length || Object.keys(ph.ai || {}).length; });
    var client = p.client || {};
    var pages = [], n = 0;
    function page(inner, cls, noFoot) { n++; pages.push('<section class="r-page ' + (cls || '') + '">' + inner + (noFoot ? '' : footer(s, n)) + '</section>'); }
    function phName(ph) { return ph.nameEn || ph.name; }
    function shotFor(ph, o) { return (ph.useAi && ph.useAi[o.id] && ph.ai[o.id]) || ph.renders[o.id]; }
    function wallOf(o) { return o.slots.walls && o.slots.walls.c; }

    /* ---- cover ---- */
    var first = options[0];
    var heroSrc = first && photos.length ? shotFor(photos[0], first) : '';
    var hero = heroSrc ? '<img src="' + heroSrc + '" alt="' + esc(phName(photos[0])) + ' in option ' + first.id + '">'
      : (first ? B().scene(first.slots, project, { label: 'Option ' + first.id + ' drawn in its colors' }) : '');
    var trio = options.map(function (o) {
      var w = wallOf(o);
      return w ? '<div class="r-trio-i">' + B().stroke(w.hex, { label: w.name }) + '<div><b>' + o.id + '</b> ' + esc(w.name) + '<span>' + esc(w.code) + '</span></div></div>' : '';
    }).join('');
    page(
      '<div class="r-cover">' +
      '<div class="r-cover-top"><img class="r-cover-logo" src="' + esc(logo) + '" alt="' + esc(s.company) + '"><span>Color Consultation</span></div>' +
      '<div class="r-cover-hero">' + hero + '</div>' +
      '<div class="r-cover-mid">' +
      '<h1>' + esc(client.name || 'Your Home') + '</h1>' +
      '<p class="r-sub">' + esc([client.space, client.town].filter(Boolean).join(', ')) + '</p>' +
      '<div class="r-trio">' + trio + '</div>' +
      '</div>' +
      '<div class="r-cover-foot">' +
      '<div><span>Prepared</span>' + esc(fmtDate(client.date)) + '</div>' +
      (s.consultant ? '<div><span>Your consultant</span>' + esc(s.consultant) + '</div>' : '') +
      '<div><span>Questions</span>' + esc(s.phone) + '<br>' + esc(s.email) + '</div>' +
      '</div></div>', 'cover', true);

    /* ---- the brief ---- */
    var rows = [];
    function row(k, v) { if (v) rows.push('<tr><th>' + esc(k) + '</th><td>' + esc(v) + '</td></tr>'); }
    row('Project', project === 'exterior' ? 'Exterior' : optLabel('room', a.room));
    row('Surfaces', list('surfaces', a.surfaces));
    if (project !== 'exterior') row('Natural light', optLabel('light', a.light) + (a.exposure && a.exposure !== 'unknown' ? ', ' + optLabel('exposure', a.exposure).toLowerCase() : ''));
    row('How it should feel', list('moods', a.moods));
    row('Style', a.style ? optLabel('style', a.style) : '');
    row('Color direction', [optLabel('depth', a.depth), a.temp !== 'any' ? optLabel('temp', a.temp) : ''].filter(Boolean).join(', '));
    row('Colors you love', list('likes', a.likes));
    row('Colors to avoid', list('avoid', a.avoid));
    row('What stays', optLabel('fixed', a.fixed));
    row('Notes', a.notes);
    var surfLabels = (a.surfaces || []).map(function (x) { return R.surfaceLabel(x, project, 'en').toLowerCase(); });
    var dirs = options.map(function (o) {
      var w = wallOf(o);
      var others = Object.keys(o.slots).filter(function (k) { return k !== 'walls' && o.slots[k].c; }).map(function (k) {
        var c = o.slots[k].c;
        return '<span class="r-mini"><i style="background:' + c.hex + '"></i>' + esc(R.surfaceLabel(k, project, 'en')) + ': ' + esc(c.name) + '</span>';
      }).join('');
      return '<div class="r-dir">' + (w ? B().stroke(w.hex, { label: w.name }) : '') +
        '<div><p class="r-dir-t"><b>Option ' + o.id + '</b> · ' + esc(o.title) + '</p><p class="r-dir-n">' + esc(w ? w.name : '') + ' <span>' + esc(w ? w.code : '') + '</span></p><div class="r-minis">' + others + '</div></div></div>';
    }).join('');
    page(header(s, logo, client) +
      '<div class="r-body">' +
      '<h2>What we heard from you</h2>' +
      '<div class="r-brief-grid"><table class="r-brief">' + rows.join('') + '</table>' +
      '<div class="r-how"><h3>How we chose your colors</h3>' +
      '<p>We matched your answers against the full Benjamin Moore and Sherwin-Williams collections. Each option is a complete scheme for your ' + esc(surfLabels.join(', ')) +
      ', balanced for your light and for the finishes that are staying. Every color in this booklet is a real paint with its official store code.</p></div></div>' +
      '<h2 class="r-h2b">Three directions</h2><div class="r-dirs">' + dirs + '</div>' +
      '</div>');

    /* ---- one page per option ---- */
    options.forEach(function (o) {
      var wall = wallOf(o);
      var keys = Object.keys(o.slots).filter(function (k) { return o.slots[k].c; });
      var sws = keys.map(function (k) { return swatch(o.slots[k].c, k, project, k === 'walls'); }).join('');
      var imgs = photos.slice(0, 2).map(function (ph) {
        var src = shotFor(ph, o);
        return src ? '<figure><img src="' + src + '" alt="' + esc(phName(ph)) + ' in option ' + o.id + '"><figcaption>' + esc(phName(ph)) + ', shown in option ' + o.id + '</figcaption></figure>' : '';
      }).filter(Boolean);
      var visual = imgs.length ? '<div class="r-shots n' + imgs.length + '">' + imgs.join('') + '</div>'
        : '<div class="r-shots n1 drawn"><figure>' + B().scene(o.slots, project, { label: 'Option ' + o.id + ' drawn in its colors' }) + '<figcaption>Illustration of the scheme. Add a photo of your room to see it there.</figcaption></figure></div>';
      page(header(s, logo, client) +
        '<div class="r-body">' +
        '<div class="r-opt-head"><span class="r-opt-badge">' + o.id + '</span>' +
        '<div><p class="r-opt-k">Option ' + o.id + ' · ' + esc(o.title) + '</p><h2>' + esc(wall ? wall.name : 'Option ' + o.id) + '</h2></div></div>' +
        visual +
        '<div class="r-palette">' + sws + '</div>' +
        (o.why && o.why.length ? '<div class="r-why"><h3>Why it works</h3><ul>' + o.why.map(function (w) { return '<li>' + esc(cap(w)) + '.</li>'; }).join('') + '</ul>' +
          (wall && o.slots.walls.note ? '<p class="soft">' + esc(o.slots.walls.note) + '</p>' : '') + '</div>' : '') +
        '</div>');
    });

    /* ---- side by side ---- */
    if (opts.compare && photos.length) {
      photos.forEach(function (ph) {
        var cells = '<figure><img src="' + ph.src + '" alt="Current"><figcaption><b>Today</b></figcaption></figure>' +
          options.map(function (o) {
            var src = shotFor(ph, o), w = wallOf(o);
            return src ? '<figure><img src="' + src + '" alt="Option ' + o.id + '"><figcaption><i style="background:' + (w ? w.hex : '#ccc') + '"></i><b>Option ' + o.id + '</b> ' + esc(w ? w.name : '') + '</figcaption></figure>' : '';
          }).join('');
        page(header(s, logo, client) + '<div class="r-body"><h2>' + esc(phName(ph)) + ', side by side</h2><div class="r-compare">' + cells + '</div></div>');
      });
    }

    /* ---- paint list ---- */
    if (opts.shopping) {
      var trs = '';
      options.forEach(function (o) {
        Object.keys(o.slots).forEach(function (k, i) {
          var c = o.slots[k].c; if (!c) return;
          var m = R.crossMatch(c);
          trs += '<tr' + (i === 0 ? ' class="first"' : '') + '><td class="opt">' + (i === 0 ? o.id : '') + '</td><td>' + esc(R.surfaceLabel(k, project, 'en')) + '</td>' +
            '<td><i class="r-dot" style="background:' + c.hex + '"></i><b>' + esc(c.name) + '</b></td><td><b>' + esc(c.code) + '</b><br><span class="soft">' + esc(F.brandName(c.brand)) + '</span></td>' +
            '<td>' + esc(sheenFor(k, project)) + '</td><td>' + esc(c.locator || '') + '</td>' +
            '<td class="soft">' + (m ? esc(m.c.name) + ' ' + esc(m.c.code) : '') + '</td></tr>';
        });
      });
      page(header(s, logo, client) + '<div class="r-body"><h2>Your paint list</h2>' +
        '<p class="soft r-intro">Give the code to the paint counter. Benjamin Moore and Sherwin-Williams codes are exact. The last column is the closest color in the other brand, which is similar but not identical.</p>' +
        '<table class="r-shop"><thead><tr><th></th><th>Surface</th><th>Color</th><th>Code</th><th>Sheen</th><th>Fan deck</th><th>Closest in other brand</th></tr></thead><tbody>' + trs + '</tbody></table>' +
        '<p class="soft small r-disclaim">Screens and printers cannot show paint color exactly, and the photos are a visualization. Please confirm every color with a physical sample on your wall before painting.</p>' +
        '</div>');
    }

    /* ---- closing: next steps + contact ---- */
    page('<div class="r-close">' +
      '<div class="r-close-logo"><img src="' + esc(logo) + '" alt="' + esc(s.company) + '"></div>' +
      '<h2>What happens next</h2>' +
      '<ol class="r-steps">' +
      '<li><span><b>Pick your favorite.</b> Choose one option, or mix them. We can swap any single color.</span></li>' +
      '<li><span><b>See it on your wall.</b> We put up large samples of your top choice so you can live with it in morning and evening light.</span></li>' +
      '<li><span><b>Lock it in writing.</b> Your estimate lists every color, code and sheen, with start and finish dates.</span></li>' +
      '</ol>' +
      '<p class="r-tag">' + esc(s.tagline) + '</p>' +
      '<div class="r-contact"><div><b>' + esc(s.company) + '</b></div><div>' + esc(s.address) + '</div><div>' + esc(s.phone) + ' · ' + esc(s.email) + '</div><div>' + esc(s.web) + '</div>' +
      (s.hic ? '<div>NJ HIC #' + esc(s.hic) + '</div>' : '') + '</div>' +
      '</div>', 'closing', true);

    return pages.join('');
  }

  root.FTReport = { build: build, esc: esc };
})(typeof window !== 'undefined' ? window : globalThis);
