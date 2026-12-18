// Keeps the game's audio alive on phones. iOS Safari leaves the Web Audio context
// "interrupted" or "suspended" after a phone call, Siri, the Control Centre or switching
// apps, and Unity does not always resume it: the game would stay silent until reload.
// Separate from WorBridge.jslib on purpose. Called once from GameAudio.Init.
mergeInto(LibraryManager.library, {
  // Unity's audio library (Audio.js: LibraryAudioWebGL, autoAddDeps '$WEBAudio') owns the
  // context. Declaring the dependency keeps the symbol from being renamed or stripped in
  // minified builds; ctx() below still checks typeof, so a missing object is a no-op.
  WorAudioKeepAlive__deps: ['$WEBAudio'],
  WorAudioKeepAlive: function () {
    if (typeof window === 'undefined' || window.__worAudioKeepAlive) return;
    window.__worAudioKeepAlive = true;
    function ctx() {
      try {
        if (typeof WEBAudio !== 'undefined' && WEBAudio && WEBAudio.audioContext) return WEBAudio.audioContext;
      } catch (e) {}
      return null;
    }
    function kick() {
      var c = ctx();
      if (!c || c.state === 'running' || c.state === 'closed') return;
      if (document.visibilityState === 'hidden') return;
      try {
        var p = c.resume();
        if (p && p.catch) p.catch(function () {});
      } catch (e) {}
    }
    document.addEventListener('visibilitychange', kick);
    window.addEventListener('pageshow', kick);
    window.addEventListener('focus', kick);
    // A tap is the only thing iOS always accepts as permission to resume.
    ['touchend', 'pointerup', 'mouseup', 'keydown'].forEach(function (t) {
      document.addEventListener(t, kick, { capture: true, passive: true });
    });
    var c = ctx();
    if (c && c.addEventListener) {
      c.addEventListener('statechange', function () {
        if (c.state === 'interrupted' || c.state === 'suspended') setTimeout(kick, 400);
      });
    }
  }
});
