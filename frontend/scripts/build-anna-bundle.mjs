import { createRequire } from "node:module";
import {
  cpSync,
  existsSync,
  mkdirSync,
  readdirSync,
  readFileSync,
  rmSync,
  statSync,
  writeFileSync,
} from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const ts = require("typescript");
const postcss = require("postcss");
const tailwindcssPostcss = require("@tailwindcss/postcss");
const terser = require("next/dist/compiled/terser");
const webpack = require("next/dist/compiled/webpack/webpack-lib");

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const FRONTEND_DIR = path.resolve(__dirname, "..");
const REPO_ROOT = path.resolve(FRONTEND_DIR, "..");

const API_URL = (
  process.env.CARE_ANNA_API_URL || "https://care-api-aytm.onrender.com"
)
  .trim()
  .replace(/\/+$/, "");

const BUNDLE_DIR = path.resolve(
  process.env.CARE_ANNA_BUNDLE_DIR ||
    path.join(REPO_ROOT, "anna-ui-bundle", "bundle")
);
const TMP_TS_DIR = path.join(FRONTEND_DIR, ".next", "anna-spa-ts");

const SOURCE_FILES = [
  path.join(FRONTEND_DIR, "lib", "api.ts"),
  path.join(FRONTEND_DIR, "components", "ChatInput.tsx"),
  path.join(FRONTEND_DIR, "components", "DetailsPanel.tsx"),
  path.join(FRONTEND_DIR, "components", "DecisionView.tsx"),
  path.join(FRONTEND_DIR, "components", "LoadingFlow.tsx"),
  path.join(FRONTEND_DIR, "app", "page.tsx"),
  path.join(FRONTEND_DIR, "scripts", "anna-entry.tsx"),
];

function transpileSources() {
  rmSync(TMP_TS_DIR, { recursive: true, force: true });
  mkdirSync(TMP_TS_DIR, { recursive: true });

  for (const absPath of SOURCE_FILES) {
    const rel = path.relative(FRONTEND_DIR, absPath);
    const outRel = rel.replace(/\.tsx?$/, ".js");
    const outPath = path.join(TMP_TS_DIR, outRel);
    mkdirSync(path.dirname(outPath), { recursive: true });

    const source = readFileSync(absPath, "utf-8");
    const transpiled = ts.transpileModule(source, {
      fileName: absPath,
      compilerOptions: {
        target: ts.ScriptTarget.ES2020,
        module: ts.ModuleKind.ESNext,
        moduleResolution: ts.ModuleResolutionKind.Bundler,
        jsx: ts.JsxEmit.ReactJSX,
        esModuleInterop: true,
        strict: true,
        skipLibCheck: true,
      },
      reportDiagnostics: true,
    });

    const errors = (transpiled.diagnostics || []).filter(
      (d) => d.category === ts.DiagnosticCategory.Error
    );
    if (errors.length > 0) {
      const formatted = ts.formatDiagnostics(errors, {
        getCurrentDirectory: () => FRONTEND_DIR,
        getCanonicalFileName: (f) => f,
        getNewLine: () => "\n",
      });
      throw new Error(`TypeScript transpile failed for ${rel}:\n${formatted}`);
    }

    writeFileSync(outPath, transpiled.outputText, "utf-8");
  }
}

async function buildCss(assetsDir) {
  const globalsPath = path.join(FRONTEND_DIR, "app", "globals.css");
  const rawCss = readFileSync(globalsPath, "utf-8");
  const outCssPath = path.join(assetsDir, "app.css");

  const result = await postcss([
    tailwindcssPostcss({ base: FRONTEND_DIR }),
  ]).process(rawCss, {
    from: globalsPath,
    to: outCssPath,
  });

  // Rewrite root-absolute public background reference so it resolves cleanly
  // relative to ./assets/app.css regardless of embedded host subpath.
  const rewrittenCss = result.css.replace(
    /url\((['"]?)\/care-bg\.jpg\1\)/g,
    'url("../care-bg.jpg")'
  );

  writeFileSync(outCssPath, rewrittenCss, "utf-8");
  return outCssPath;
}

function buildJs() {
  return new Promise((resolvePromise, rejectPromise) => {
    const entryFile = path.join(TMP_TS_DIR, "scripts", "anna-entry.js");
    const compiler = webpack({
      mode: "production",
      entry: entryFile,
      output: {
        path: BUNDLE_DIR,
        filename: "assets/app.js",
        publicPath: "./",
        clean: false,
      },
      resolve: {
        alias: {
          "@": TMP_TS_DIR,
        },
        extensions: [".js", ".mjs", ".json"],
        fullySpecified: false,
        modules: [path.join(FRONTEND_DIR, "node_modules"), "node_modules"],
      },
      module: {
        rules: [
          {
            test: /\.js$/,
            include: TMP_TS_DIR,
            type: "javascript/esm",
          },
        ],
      },
      optimization: {
        minimize: false,
        splitChunks: false,
        runtimeChunk: false,
      },
      plugins: [
        new webpack.optimize.LimitChunkCountPlugin({ maxChunks: 1 }),
        new webpack.DefinePlugin({
          "process.env.NODE_ENV": JSON.stringify("production"),
          "process.env.NEXT_PUBLIC_API_URL": JSON.stringify(API_URL),
          "process.env.NEXT_PUBLIC_CARE_DEMO_MODE": JSON.stringify("false"),
        }),
      ],
      stats: "errors-warnings",
    });

    compiler.run((err, stats) => {
      const closeErrHandler = () => {
        if (err) return rejectPromise(err);
        if (stats && stats.hasErrors()) {
          return rejectPromise(
            new Error(stats.toString({ all: false, errors: true }))
          );
        }
        resolvePromise(stats);
      };
      compiler.close((closeErr) => {
        if (closeErr && !err) {
          rejectPromise(closeErr);
          return;
        }
        closeErrHandler();
      });
    });
  });
}

const NEXT_TEMPLATE_SVGS = new Set([
  "file.svg",
  "globe.svg",
  "next.svg",
  "vercel.svg",
  "window.svg",
]);

function copyStaticAssets() {
  const publicDir = path.join(FRONTEND_DIR, "public");
  if (existsSync(publicDir)) {
    for (const name of readdirSync(publicDir)) {
      if (NEXT_TEMPLATE_SVGS.has(name)) continue;
      const src = path.join(publicDir, name);
      if (statSync(src).isFile()) {
        cpSync(src, path.join(BUNDLE_DIR, name));
      }
    }
  }
  const faviconPath = path.join(FRONTEND_DIR, "app", "favicon.ico");
  if (existsSync(faviconPath)) {
    cpSync(faviconPath, path.join(BUNDLE_DIR, "favicon.ico"));
  }
}

function writeIndexHtml() {
  const html = `<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>CARE — Customer Autonomous Resolution Engine</title>
    <meta
      name="description"
      content="An intelligent assistant that analyzes your request and makes the best decision for you. Fast, transparent, human-first customer support."
    />
    <link rel="icon" href="./favicon.ico" />
    <link rel="stylesheet" href="./assets/app.css" />
    <script src="./assets/app.js" defer></script>
  </head>
  <body class="antialiased">
    <div id="root"></div>
  </body>
</html>
`;
  writeFileSync(path.join(BUNDLE_DIR, "index.html"), html, "utf-8");
}

function verifyBundle() {
  const indexHtml = readFileSync(path.join(BUNDLE_DIR, "index.html"), "utf-8");
  const appCss = readFileSync(
    path.join(BUNDLE_DIR, "assets", "app.css"),
    "utf-8"
  );
  const appJs = readFileSync(
    path.join(BUNDLE_DIR, "assets", "app.js"),
    "utf-8"
  );

  // Strict CSP: zero inline scripts or inline styles in index.html
  if (/<script(?![^>]*\bsrc=)[^>]*>/i.test(indexHtml)) {
    throw new Error("CSP check failed: inline <script> tag found in index.html");
  }
  if (/<style\b/i.test(indexHtml)) {
    throw new Error("CSP check failed: inline <style> tag found in index.html");
  }

  // Relative asset paths only (no root-absolute /_next/ or /assets/ or /care-bg.jpg)
  for (const [label, content] of [
    ["index.html", indexHtml],
    ["assets/app.css", appCss],
  ]) {
    if (/(?:href|src)=["']\/(?!\/)|url\(["']?\/care-bg\.jpg/.test(content)) {
      throw new Error(
        `Relative-path check failed: root-absolute asset reference in ${label}`
      );
    }
  }
  if (appJs.includes("/_next/")) {
    throw new Error("Bundle check failed: unexpected /_next/ reference in app.js");
  }
  if (!appCss.includes("../care-bg.jpg")) {
    throw new Error("CSS check failed: expected relative ../care-bg.jpg reference");
  }
  if (!appJs.includes(API_URL)) {
    throw new Error(`API check failed: ${API_URL} not embedded in app.js`);
  }
  if (!appJs.includes("customer_id") || !appJs.includes("order_id")) {
    throw new Error("Payload check failed: customer_id or order_id missing in app.js");
  }
  if (!existsSync(path.join(BUNDLE_DIR, "care-bg.jpg"))) {
    throw new Error("Asset check failed: care-bg.jpg missing from bundle root");
  }
}

async function main() {
  rmSync(BUNDLE_DIR, { recursive: true, force: true });
  const assetsDir = path.join(BUNDLE_DIR, "assets");
  mkdirSync(assetsDir, { recursive: true });

  try {
    transpileSources();
    await buildCss(assetsDir);
    await buildJs();
    const outJsPath = path.join(BUNDLE_DIR, "assets", "app.js");
    const minified = await terser.minify(readFileSync(outJsPath, "utf-8"), {
      compress: true,
      mangle: true,
      format: { comments: false },
    });
    if (!minified.code) {
      throw new Error("Terser minification produced empty output for assets/app.js");
    }
    writeFileSync(outJsPath, minified.code, "utf-8");
    copyStaticAssets();
    writeIndexHtml();
    verifyBundle();

    const files = [];
    const walk = (dir) => {
      for (const entry of readdirSync(dir, { withFileTypes: true })) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) walk(full);
        else {
          files.push({
            path: path.relative(BUNDLE_DIR, full).replace(/\\/g, "/"),
            bytes: statSync(full).size,
          });
        }
      }
    };
    walk(BUNDLE_DIR);

    console.log(`[build-anna-bundle] API endpoint: ${API_URL}/process`);
    console.log(`[build-anna-bundle] Output dir:   ${BUNDLE_DIR}`);
    for (const f of files.sort((a, b) => a.path.localeCompare(b.path))) {
      console.log(`  - ${f.path} (${f.bytes} bytes)`);
    }
  } finally {
    rmSync(TMP_TS_DIR, { recursive: true, force: true });
  }
}

main().catch((err) => {
  console.error("[build-anna-bundle] FAILED:", err);
  process.exit(1);
});
