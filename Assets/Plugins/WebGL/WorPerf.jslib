mergeInto(LibraryManager.library, {
  // ?perf readout: size of the game's WebAssembly memory in MB (what Safari counts
  // against the tab), or -1 when it can't be read.
  WorHeapMB: function () {
    try { return Math.round(HEAPU8.length / 1048576); } catch (e) { return -1; }
  }
});
