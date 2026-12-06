import { build } from "esbuild";
import { readFile, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";

const file = new URL("../../index.html", import.meta.url);
const html = await readFile(file, "utf8");
const start = "/* BEGIN packaged texture renderer */";
const end = "/* END packaged texture renderer */";
const first = html.indexOf(start);
const last = html.indexOf(end);
if (first < 0 || last < first || html.lastIndexOf(start) !== first || html.lastIndexOf(end) !== last)
  throw new Error("Expected a single renderer slot in index.html");
const result = await build({
  entryPoints: [fileURLToPath(new URL("renderer.js", import.meta.url))],
  format: "iife", globalName: "renderer", bundle: true, minify: true,
  legalComments: "inline", target: "es2020", write: false
});
const license = await readFile(new URL("node_modules/three/LICENSE", import.meta.url), "utf8");
const body = "\n/* " + license.trim() + " */\n" + result.outputFiles[0].text;
await writeFile(file, html.slice(0, first + start.length) + body + html.slice(last));
