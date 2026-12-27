// Мост между игрой и потоками Python. Игра опрашивает его каждый кадр и никогда не ждёт.
"use strict";

window.botarenaPython = (() => {
  const BUFFER_BYTES = 1 << 20;
  const encoder = new TextEncoder();
  const running = new Map();
  let nextId = 1;
  let spare = null;

  function create() {
    const slot = { inbox: [], ready: false, request: null };
    const control = new SharedArrayBuffer(8);
    const data = new SharedArrayBuffer(BUFFER_BYTES);
    const interrupt = new SharedArrayBuffer(1);
    slot.flags = new Int32Array(control);
    slot.bytes = new Uint8Array(data);
    slot.interrupt = new Uint8Array(interrupt);
    slot.worker = new Worker("python_worker.js", { type: "module" });
    slot.worker.onmessage = (event) => {
      slot.inbox.push(event.data);
      if (!slot.ready) {
        slot.ready = true;
        if (slot.request !== null) send(slot, slot.request);
      }
    };
    slot.worker.onerror = (event) => slot.inbox.push(
      JSON.stringify({ type: "broken", message: event.message || "Web Worker" }));
    slot.worker.postMessage({ control, data, interrupt });
    return slot;
  }

  // Полотно памяти общее с потоком: сначала текст, потом сигнал.
  function send(slot, text) {
    const raw = encoder.encode(text);
    slot.bytes.set(raw.subarray(0, BUFFER_BYTES));
    Atomics.store(slot.flags, 1, Math.min(raw.length, BUFFER_BYTES));
    Atomics.store(slot.flags, 0, 1);
    Atomics.notify(slot.flags, 0);
  }

  return {
    available: () => window.crossOriginIsolated === true,
    // Python загружается заранее, чтобы первый запуск не ждал.
    warm() {
      if (spare === null) spare = create();
    },
    start(request) {
      const slot = spare ?? create();
      spare = null;
      const id = nextId++;
      running.set(id, slot);
      slot.request = request;
      if (slot.ready) send(slot, request);
      setTimeout(() => this.warm(), 50);
      return id;
    },
    poll(id) {
      const slot = running.get(id);
      if (!slot || slot.inbox.length === 0) return "";
      const messages = `[${slot.inbox.join(",")}]`;
      slot.inbox = [];
      return messages;
    },
    reply(id, text) {
      const slot = running.get(id);
      if (slot) send(slot, text);
    },
    interrupt(id) {
      const slot = running.get(id);
      if (slot) slot.interrupt[0] = 2;
    },
    stop(id) {
      running.get(id)?.worker.terminate();
      running.delete(id);
    },
  };
})();
