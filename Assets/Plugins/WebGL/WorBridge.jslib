mergeInto(LibraryManager.library, {
  // Sets how many screen pixels per CSS pixel the game renders at (sharper text and
  // edges vs. speed). Remembered for the next visit and applied right away.
  WorSetPixelRatio: function (ratio) {
    try { localStorage.setItem("wor_dpr", String(ratio)); } catch (e) {}
    var r = Math.min(ratio, window.devicePixelRatio || 1);
    if (typeof Module !== "undefined") Module.devicePixelRatio = r;
    if (window.worConfig) window.worConfig.devicePixelRatio = r;
    if (window.worResize) window.worResize();
  },

  // Home screen install (see index.html): 0 nothing to offer, 1 the browser can
  // install it now, 2 iPhone/iPad steps, 3 Android menu steps.
  WorInstallState: function () {
    try { return window.worInstall ? window.worInstall.state() : 0; } catch (e) { return 0; }
  },

  // The iPhone notch / home-bar insets (CSS env(safe-area-inset-*)) as seen on the game
  // canvas, in canvas pixels. side: 0 left, 1 right, 2 top, 3 bottom. Unity's own
  // Screen.safeArea is always the full canvas in the browser. "?sa=0" in the address
  // turns this off, "?sa=47" pretends a 47 CSS px notch on both sides (21 px home bar).
  WorSafeInset: function (side) {
    try {
      var c = (typeof Module !== "undefined" && Module.canvas) || document.querySelector("#unity-canvas");
      if (!c) return 0;
      var r = c.getBoundingClientRect();
      if (r.width <= 0 || r.height <= 0) return 0;
      var w = window.innerWidth, h = window.innerHeight, s;
      var m = /[?&]sa=([0-9.]+)/.exec(location.search);
      if (m) {
        var v = parseFloat(m[1]) || 0;
        s = { left: v, right: w - v, top: 0, bottom: h - Math.round(v * 0.45) };
      } else {
        var probe = document.getElementById("wor-safe");
        if (!probe) {
          probe = document.createElement("div");
          probe.id = "wor-safe";
          probe.style.cssText = "position:fixed;left:env(safe-area-inset-left);right:env(safe-area-inset-right);top:env(safe-area-inset-top);bottom:env(safe-area-inset-bottom);visibility:hidden;pointer-events:none;z-index:-1";
          document.body.appendChild(probe);
        }
        s = probe.getBoundingClientRect();
      }
      var px;
      if (side === 0) px = (s.left - r.left) * c.width / r.width;
      else if (side === 1) px = (r.right - s.right) * c.width / r.width;
      else if (side === 2) px = (s.top - r.top) * c.height / r.height;
      else px = (r.bottom - s.bottom) * c.height / r.height;
      return px > 0 ? px : 0;
    } catch (e) { return 0; }
  },

  // 1 on a phone or tablet: the page's check (index.html sets window.worIsMobile), which
  // also counts an iPad, whose Safari reports a Mac and so is not "mobile" to Unity.
  WorIsMobile: function () {
    try {
      if (typeof window.worIsMobile === 'boolean') return window.worIsMobile ? 1 : 0;
      var ua = navigator.userAgent || '';
      return (/iPhone|iPad|iPod|Android/i.test(ua) || (navigator.maxTouchPoints > 1 && /Macintosh/.test(ua))) ? 1 : 0;
    } catch (e) { return 0; }
  },

  // Opens the browser's own install sheet. Called from a button press, which the
  // browser requires; Unity forwards it within the same tap.
  WorInstallPrompt: function () {
    try { if (window.worInstall) window.worInstall.prompt(); } catch (e) {}
  }
});
