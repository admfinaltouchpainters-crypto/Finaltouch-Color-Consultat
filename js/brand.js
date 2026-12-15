/* Brand drawing kit: the Final Touch brushstroke as a paint swatch, and a drawn room
   (interior or house front) painted with the exact colors of an option. Pure SVG strings. */
(function (root) {
  'use strict';
  var uid = 0;

  // The logo's brushstroke (ragged ends), normalized to a 500x100 box.
  var STROKE = 'M10 20 C48 7 128 3 240 2 C340 1 430 4 490 10 L484 17 L496 23 L486 30 L498 37 L487 44 L497 52 L485 59 L494 67 L482 74 L490 81 ' +
    'C420 89 320 93 230 93 C140 93 60 90 16 85 L24 78 L8 72 L20 65 L4 57 L18 50 L2 43 L17 35 L6 28 Z';

  function hexToRgb(h) {
    h = String(h || '#cccccc').replace('#', '');
    if (h.length === 3) h = h.split('').map(function (x) { return x + x; }).join('');
    var n = parseInt(h, 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }
  function shade(hex, f) {
    var c = hexToRgb(hex).map(function (v) { return Math.max(0, Math.min(255, Math.round(v * f))); });
    return 'rgb(' + c.join(',') + ')';
  }
  function luminance(hex) {
    var c = hexToRgb(hex);
    return (0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]) / 255;
  }

  /* A brushstroke filled with the paint color. Light paints get a soft edge so they read on white paper. */
  function stroke(hex, opts) {
    opts = opts || {};
    var id = 'bs' + (++uid);
    var light = luminance(hex) > 0.86;
    return '<svg class="brush' + (opts.cls ? ' ' + opts.cls : '') + '" viewBox="0 0 500 96" preserveAspectRatio="none" role="img" aria-label="' + (opts.label || 'paint swatch') + '">' +
      '<defs><linearGradient id="' + id + '" x1="0" y1="0" x2="0" y2="1">' +
      '<stop offset="0" stop-color="#fff" stop-opacity=".10"/><stop offset=".5" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".07"/></linearGradient></defs>' +
      (light ? '<path d="' + STROKE + '" fill="#122436" opacity=".10" transform="translate(3 3)"/>' : '') +
      '<path d="' + STROKE + '" fill="' + hex + '"/>' +
      '<path d="' + STROKE + '" fill="url(#' + id + ')"/>' +
      '<g fill="' + (light ? '#000' : '#fff') + '" opacity=".035"><rect x="30" y="22" width="420" height="1.5"/><rect x="40" y="66" width="410" height="1.5"/></g>' +
      '</svg>';
  }

  function col(slots, k, fb) { var s = slots[k]; return s && s.c ? s.c.hex : (s && s.hex) || fb; }

  /* Interior: one-point perspective room. Side wall on the right becomes the accent wall when there is one. */
  function room(slots, opts) {
    opts = opts || {};
    var id = 'rm' + (++uid);
    var wall = col(slots, 'walls', '#E9E4DA');
    var accent = col(slots, 'accent', null);
    var trim = col(slots, 'trim', '#F4F2EC');
    var ceil = col(slots, 'ceiling', '#F6F5F1');
    var door = col(slots, 'doors', trim);
    var cab = col(slots, 'cabinets', null);
    // back wall box
    var L = 92, R = 308, T = 62, B = 214;
    var s = '';
    s += '<defs>' +
      '<linearGradient id="' + id + 'f" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#9C7652"/><stop offset="1" stop-color="#6E4E33"/></linearGradient>' +
      '<linearGradient id="' + id + 's" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#CFE0EE"/><stop offset="1" stop-color="#EEF3F2"/></linearGradient>' +
      '<linearGradient id="' + id + 'l" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#000" stop-opacity=".10"/><stop offset="1" stop-color="#000" stop-opacity="0"/></linearGradient>' +
      '<linearGradient id="' + id + 'r" x1="1" y1="0" x2="0" y2="0"><stop offset="0" stop-color="#000" stop-opacity=".14"/><stop offset="1" stop-color="#000" stop-opacity=".02"/></linearGradient>' +
      '</defs>';
    // ceiling, floor
    s += '<polygon points="0,0 400,0 ' + R + ',' + T + ' ' + L + ',' + T + '" fill="' + shade(ceil, 0.97) + '"/>';
    s += '<polygon points="0,260 400,260 ' + R + ',' + B + ' ' + L + ',' + B + '" fill="url(#' + id + 'f)"/>';
    s += '<g stroke="#000" stroke-opacity=".08" stroke-width="1"><line x1="60" y1="260" x2="' + (L + 40) + '" y2="' + B + '"/><line x1="160" y1="260" x2="' + (L + 95) + '" y2="' + B + '"/><line x1="250" y1="260" x2="' + (L + 150) + '" y2="' + B + '"/><line x1="340" y1="260" x2="' + (R - 20) + '" y2="' + B + '"/></g>';
    // side walls
    s += '<polygon points="0,0 ' + L + ',' + T + ' ' + L + ',' + B + ' 0,260" fill="' + wall + '"/><polygon points="0,0 ' + L + ',' + T + ' ' + L + ',' + B + ' 0,260" fill="url(#' + id + 'l)"/>';
    var rightWall = accent || wall;
    s += '<polygon points="400,0 ' + R + ',' + T + ' ' + R + ',' + B + ' 400,260" fill="' + rightWall + '"/><polygon points="400,0 ' + R + ',' + T + ' ' + R + ',' + B + ' 400,260" fill="url(#' + id + 'r)"/>';
    // back wall
    s += '<rect x="' + L + '" y="' + T + '" width="' + (R - L) + '" height="' + (B - T) + '" fill="' + wall + '"/>';
    // crown molding (back + sides) and baseboard
    s += '<polygon points="' + L + ',' + T + ' ' + R + ',' + T + ' ' + R + ',' + (T + 6) + ' ' + L + ',' + (T + 6) + '" fill="' + trim + '"/>';
    s += '<polygon points="0,0 ' + L + ',' + T + ' ' + L + ',' + (T + 6) + ' 0,10" fill="' + shade(trim, 0.93) + '"/>';
    s += '<polygon points="400,0 ' + R + ',' + T + ' ' + R + ',' + (T + 6) + ' 400,10" fill="' + shade(trim, 0.9) + '"/>';
    s += '<rect x="' + L + '" y="' + (B - 9) + '" width="' + (R - L) + '" height="9" fill="' + trim + '"/>';
    s += '<polygon points="0,244 ' + L + ',' + (B - 9) + ' ' + L + ',' + B + ' 0,260" fill="' + shade(trim, 0.93) + '"/>';
    s += '<polygon points="400,244 ' + R + ',' + (B - 9) + ' ' + R + ',' + B + ' 400,260" fill="' + shade(trim, 0.9) + '"/>';
    // window on back wall
    var wx = 176, wy = 92, ww = 70, wh = 82;
    s += '<rect x="' + (wx - 6) + '" y="' + (wy - 6) + '" width="' + (ww + 12) + '" height="' + (wh + 14) + '" fill="' + trim + '"/>';
    s += '<rect x="' + wx + '" y="' + wy + '" width="' + ww + '" height="' + wh + '" fill="url(#' + id + 's)"/>';
    s += '<g fill="' + trim + '"><rect x="' + (wx + ww / 2 - 1.5) + '" y="' + wy + '" width="3" height="' + wh + '"/><rect x="' + wx + '" y="' + (wy + wh / 2 - 1.5) + '" width="' + ww + '" height="3"/></g>';
    s += '<rect x="' + (wx - 10) + '" y="' + (wy + wh + 6) + '" width="' + (ww + 20) + '" height="4" fill="' + shade(trim, 0.95) + '"/>';
    // door on left side wall (perspective), casing in trim
    s += '<polygon points="22,92 66,113 66,' + (B - 1) + ' 22,' + (238) + '" fill="' + shade(trim, 0.9) + '"/>';
    s += '<polygon points="27,99 61,115 61,' + (B - 2) + ' 27,' + (234) + '" fill="' + shade(door, 0.94) + '"/>';
    s += '<g fill="none" stroke="#000" stroke-opacity=".07"><polygon points="32,108 56,119 56,152 32,146"/><polygon points="32,160 56,164 56,' + (B - 12) + ' 32,' + (222) + '"/></g>';
    s += '<circle cx="54" cy="166" r="2.2" fill="#B08D4A"/>';
    if (cab) {
      // base cabinets with counter along the back wall, right side
      s += '<rect x="246" y="' + (B - 52) + '" width="' + (R - 246) + '" height="48" fill="' + cab + '"/>';
      s += '<rect x="243" y="' + (B - 57) + '" width="' + (R - 240) + '" height="6" fill="#E9E6E1"/>';
      s += '<g fill="none" stroke="#000" stroke-opacity=".12"><rect x="250" y="' + (B - 47) + '" width="25" height="39"/><rect x="279" y="' + (B - 47) + '" width="25" height="39"/></g>';
      s += '<rect x="250" y="' + (T + 18) + '" width="' + (R - 254) + '" height="40" fill="' + cab + '"/>';
      s += '<g fill="none" stroke="#000" stroke-opacity=".12"><rect x="254" y="' + (T + 22) + '" width="22" height="32"/><rect x="280" y="' + (T + 22) + '" width="22" height="32"/></g>';
    } else {
      // a sofa and a framed print, so the room reads at a glance
      s += '<rect x="106" y="' + (B - 26) + '" width="74" height="26" rx="5" fill="#3E4A57"/><rect x="100" y="' + (B - 10) + '" width="86" height="20" rx="5" fill="#4A5765"/>' +
        '<g fill="#2A2622"><rect x="106" y="' + (B + 10) + '" width="3" height="5"/><rect x="177" y="' + (B + 10) + '" width="3" height="5"/></g>' +
        '<ellipse cx="143" cy="' + (B + 16) + '" rx="48" ry="4" fill="#000" opacity=".12"/>';
      s += '<rect x="260" y="104" width="32" height="40" fill="#2E2B28"/><rect x="263" y="107" width="26" height="34" fill="#D8CDBB"/>';
    }
    // light falloff from the window
    s += '<rect x="' + L + '" y="' + T + '" width="' + (R - L) + '" height="' + (B - T) + '" fill="#fff" opacity=".04"/>';
    return '<svg class="roomsvg" viewBox="0 0 400 260" preserveAspectRatio="xMidYMid slice" role="img" aria-label="' + (opts.label || 'Room drawn in these colors') + '">' + s + '</svg>';
  }

  /* Exterior: a two-story colonial front. */
  function house(slots, opts) {
    opts = opts || {};
    var id = 'hs' + (++uid);
    var body = col(slots, 'walls', '#D9D6CE');
    var trim = col(slots, 'trim', '#F4F2EC');
    var door = col(slots, 'doors', null) || col(slots, 'accent', '#122436');
    var shut = col(slots, 'accent', null) || shade(body, 0.55);
    var s = '<defs><linearGradient id="' + id + 'k" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#B9D3E8"/><stop offset="1" stop-color="#E7EEF2"/></linearGradient>' +
      '<linearGradient id="' + id + 'g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7C9B5E"/><stop offset="1" stop-color="#5D7A45"/></linearGradient>' +
      '<pattern id="' + id + 'p" width="8" height="9" patternUnits="userSpaceOnUse"><rect width="8" height="9" fill="' + body + '"/><rect y="8" width="8" height="1" fill="#000" opacity=".09"/></pattern></defs>';
    s += '<rect width="400" height="260" fill="url(#' + id + 'k)"/>';
    s += '<rect y="214" width="400" height="46" fill="url(#' + id + 'g)"/>';
    // roof
    s += '<polygon points="64,96 200,34 336,96" fill="#4A4D52"/><polygon points="58,98 200,30 342,98 336,100 200,38 64,100" fill="' + trim + '"/>';
    // body
    s += '<rect x="76" y="98" width="248" height="118" fill="url(#' + id + 'p)"/>';
    s += '<rect x="76" y="98" width="248" height="5" fill="' + trim + '"/>';
    s += '<rect x="74" y="98" width="6" height="118" fill="' + trim + '"/><rect x="320" y="98" width="6" height="118" fill="' + trim + '"/>';
    s += '<rect x="72" y="212" width="256" height="6" fill="' + shade(trim, 0.92) + '"/>';
    function win(x, y) {
      return '<rect x="' + (x - 11) + '" y="' + y + '" width="9" height="34" fill="' + shut + '"/><rect x="' + (x + 28) + '" y="' + y + '" width="9" height="34" fill="' + shut + '"/>' +
        '<rect x="' + (x - 2) + '" y="' + (y - 2) + '" width="30" height="38" fill="' + trim + '"/><rect x="' + x + '" y="' + y + '" width="26" height="34" fill="#9FB4C4"/>' +
        '<g fill="' + trim + '"><rect x="' + (x + 12) + '" y="' + y + '" width="2" height="34"/><rect x="' + x + '" y="' + (y + 16) + '" width="26" height="2"/></g>';
    }
    s += win(106, 116) + win(268, 116) + win(106, 166) + win(268, 166) + win(187, 116);
    // door with surround
    s += '<rect x="180" y="158" width="40" height="58" fill="' + trim + '"/><polygon points="176,160 200,146 224,160" fill="' + trim + '"/>';
    s += '<rect x="186" y="164" width="28" height="52" fill="' + door + '"/>';
    s += '<g fill="none" stroke="#000" stroke-opacity=".12"><rect x="190" y="168" width="20" height="18"/><rect x="190" y="192" width="20" height="20"/></g><circle cx="208" cy="192" r="1.6" fill="#C9A24A"/>';
    s += '<rect x="170" y="216" width="60" height="5" fill="#B9B4AB"/>';
    // shrubs
    s += '<g fill="#486B3A"><ellipse cx="96" cy="214" rx="22" ry="12"/><ellipse cx="150" cy="215" rx="18" ry="10"/><ellipse cx="252" cy="215" rx="18" ry="10"/><ellipse cx="304" cy="214" rx="22" ry="12"/></g>';
    return '<svg class="roomsvg" viewBox="0 0 400 260" preserveAspectRatio="xMidYMid slice" role="img" aria-label="' + (opts.label || 'House drawn in these colors') + '">' + s + '</svg>';
  }

  function scene(slots, project, opts) { return project === 'exterior' ? house(slots, opts) : room(slots, opts); }

  root.FTBrand = { stroke: stroke, room: room, house: house, scene: scene, shade: shade, luminance: luminance };
})(typeof window !== 'undefined' ? window : globalThis);
