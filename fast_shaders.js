// Ускоряет первый запуск на Windows. Общие шейдеры Godot готовятся ко всем видам ламп сразу, и браузер
// переводит каждый по 2–3 секунды. В игре светит только солнце, поэтому остальные лампы отключаются
// теми же ключами, которыми их отключает сам Godot. Появятся лампы в игре — этот файл нужно убрать.
"use strict";

(() => {
  const UNUSED = ["DISABLE_LIGHTMAP", "DISABLE_LIGHT_OMNI", "DISABLE_LIGHT_SPOT", "DISABLE_LIGHT_AREA"];
  const prototype = window.WebGL2RenderingContext?.prototype;
  if (!prototype) return;
  const original = prototype.shaderSource;
  prototype.shaderSource = function (shader, source) {
    if (source.includes("#define DISABLE_REFLECTION_PROBE") && source.includes("#define BASE_PASS")) {
      const missing = UNUSED.filter((name) => !source.includes(`#define ${name}\n`));
      source = source.replace("#define BASE_PASS", missing.map((name) => `#define ${name}\n`).join("") + "#define BASE_PASS");
    }
    return original.call(this, shader, source);
  };
})();
