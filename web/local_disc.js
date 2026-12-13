// Runs in the preloaded pthread workers before the game starts. The file
// message precedes the thread's run message on the same Worker connection.
// Keep Emscripten's own messages untouched.
if (typeof WorkerGlobalScope !== 'undefined' && self instanceof WorkerGlobalScope) {
  self.addEventListener('message', event => {
    if (event.data?.cmd !== 'ps2web-local-disc') return;
    event.stopImmediatePropagation();
    // A restarted session must never reuse a different file's cached sectors.
    Module.readLocalDisc = undefined;
    const blocks = event.data.blocks;
    if (blocks) {
      Module.readLocalDisc = (offset, size, destination) => {
        const block = blocks.get(offset);
        if (!block || block.byteLength !== size || destination.byteLength !== size) return false;
        destination.set(block);
        return true;
      };
      return;
    }
    if (typeof FileReaderSync === 'undefined' || !(event.data.file instanceof Blob)) return;
    const file = event.data.file;
    const reader = new FileReaderSync();
    Module.readLocalDisc = (offset, size, destination) => {
      try {
        const data = reader.readAsArrayBuffer(file.slice(offset, offset + size));
        if (data.byteLength !== size) return false;
        destination.set(new Uint8Array(data));
        return true;
      } catch {
        // Let the normal asynchronous reader handle errors and retries.
        return false;
      }
    };
  }, true);
}
