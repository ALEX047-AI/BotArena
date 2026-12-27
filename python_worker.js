// Отдельный поток браузера с настоящим Python (Pyodide). Один поток — одна программа.
import { loadPyodide } from "./pyodide/pyodide.mjs";

const FILES = ["botarena_runtime", "code_tools", "errors", "guard", "robot_api", "texts", "web_runtime"];
const HOME = "/botarena";
const decoder = new TextDecoder();

self.onmessage = async (event) => {
  const { control, data, interrupt } = event.data;
  const flags = new Int32Array(control); // [0] — ответ готов, [1] — его длина в байтах
  const bytes = new Uint8Array(data);
  try {
    const python = await loadPyodide({ indexURL: new URL("./pyodide/", import.meta.url).href });
    python.FS.mkdirTree(HOME);
    await Promise.all(FILES.map(async (name) => {
      const answer = await fetch(new URL(`./runtime/${name}.py`, import.meta.url));
      if (!answer.ok) throw new Error(`${name}.py: ${answer.status}`);
      python.FS.writeFile(`${HOME}/${name}.py`, await answer.text());
    }));
    python.runPython(`import sys; sys.path.insert(0, "${HOME}"); import web_runtime`);
    python.setInterruptBuffer(new Uint8Array(interrupt));
    const run = python.pyimport("web_runtime").main;
    const post = (text) => self.postMessage(text);
    // Поток засыпает до ответа игры, поэтому robot.move() ждёт робота, как на компьютере.
    const wait = () => {
      Atomics.wait(flags, 0, 0);
      const text = decoder.decode(bytes.slice(0, flags[1]));
      Atomics.store(flags, 0, 0);
      return text;
    };
    post(JSON.stringify({ type: "hello", python: python.runPython("sys.version.split()[0]") }));
    run(wait(), post, wait);
  } catch (error) {
    self.postMessage(JSON.stringify({ type: "broken", message: String(error.message || error).slice(-400) }));
  }
};
