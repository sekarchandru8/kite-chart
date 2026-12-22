// ESLint for the page's scripts and their tests; run by tools/lint.py.
// The page loads its scripts as classic <script>s sharing one global scope,
// so every file's top-level names are globals for the others: they're read
// from the files here (no hand-kept list to go stale).
import js from "@eslint/js";
import globals from "globals";
import { readFileSync, readdirSync } from "fs";

const JS_DIR = new URL("../app/static/js/", import.meta.url);
const pageGlobals = { LightweightCharts: "readonly" };     // the chart library
const TOP = /^(?:async\s+)?function\s+([A-Za-z_$][\w$]*)|^class\s+([A-Za-z_$][\w$]*)|^(?:const|let|var)\s+([^=;]+?)\s*[=;]/gm;
for (const f of readdirSync(JS_DIR).filter((n) => n.endsWith(".js"))) {
  for (const m of readFileSync(new URL(f, JS_DIR), "utf8").matchAll(TOP)) {
    const names = m[1] || m[2] ? [m[1] || m[2]] : m[3].split(",").map((x) => x.split("=")[0].trim());
    for (const n of names) if (/^[A-Za-z_$][\w$]*$/.test(n)) pageGlobals[n] = "writable";
  }
}

export default [
  js.configs.recommended,
  {
    files: ["app/static/js/*.js"],
    languageOptions: { ecmaVersion: 2023, sourceType: "script", globals: { ...globals.browser, ...pageGlobals } },
    rules: {
      "no-unused-vars": ["warn", { vars: "local", args: "after-used", caughtErrors: "all", caughtErrorsIgnorePattern: "^_" }],
      "no-redeclare": "off",             // each file's own top-level names are also page globals
      "no-empty": ["warn", { allowEmptyCatch: false }],
      "no-useless-catch": "warn", "no-unreachable": "warn", "no-unused-expressions": "warn",
      "no-self-compare": "warn", "no-useless-return": "warn", "no-lonely-if": "warn",
      "no-unneeded-ternary": "warn", "no-useless-concat": "warn",
      "require-await": "warn", "no-promise-executor-return": "warn", "no-unmodified-loop-condition": "warn",
      "no-constant-binary-expression": "warn", "no-dupe-else-if": "warn",
    },
  },
  {
    files: ["app/tests/js/*.js"],
    languageOptions: { ecmaVersion: 2023, sourceType: "commonjs", globals: { ...globals.node } },
    rules: { "no-unused-vars": ["warn", { caughtErrors: "all" }] },
  },
];
