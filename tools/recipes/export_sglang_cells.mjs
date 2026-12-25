// Print every cell of SGLang's cookbook with its complete command, as JSON.
// It runs the command engine that SGLang keeps in docs/src/snippets/_deployment.jsx, the same way as
// SGLang's own docs/scripts/export_commands.mjs, but keeps multi-node cells and writes nothing.
//   node --permission --allow-fs-read=SGLANG --allow-fs-read=THIS_FOLDER export_sglang_cells.mjs SGLANG > cells.json
import { readFileSync, readdirSync } from "node:fs";
import { join, relative } from "node:path";
const root = process.argv[2], docs = join(root, "docs"), configsDir = join(docs, "src/snippets/configs");
const src = readFileSync(join(docs, "src/snippets/_deployment.jsx"), "utf8");
const a = src.indexOf("// ==== COMMAND ENGINE ===="), b = src.indexOf("// ==== end COMMAND ENGINE ====");
const createEngine = new Function("config", `${src.slice(a, b)}
return { renderCommand, findCell, cellNnodes, cellVerifyStatus, resolveModelName, validateSelection, matchDimSpecs, overlayDimSpecs };`);
const walk = d => readdirSync(d, { withFileTypes: true }).sort((a,b) => a.name < b.name ? -1 : a.name > b.name ? 1 : 0).flatMap(e => e.isDirectory() ? walk(join(d, e.name)) : [join(d, e.name)]);
const pages = new Map();
for (const p of walk(join(docs, "cookbook")).filter(p => p.endsWith(".mdx"))) {
  const s = readFileSync(p, "utf8"), n = s.match(/import\s*{\s*config\s*}\s*from\s*"\/src\/snippets\/configs\/([^"]+)"/)?.[1];
  if (n && s.includes("<Deployment")) pages.set(n, [...(pages.get(n) || []), relative(root, p)]);
}
const out = [], failed = [];
for (const [name, paths] of pages) {
  try {
    const { config } = await import("data:text/javascript," + encodeURIComponent(readFileSync(join(configsDir, name), "utf8")));
    const e = createEngine(config);
    const ph = Object.fromEntries(Object.entries(config.placeholders || {}).map(([k, s]) => [k, s.default ?? ""]));
    for (const base of config.cells || []) {
      const row = { config: name, pages: paths, match: base.match };
      try {
        const sel = e.validateSelection(config.cells, base.match), cell = e.findCell(config.cells, sel);
        Object.assign(row, { hw: sel.hw, model: e.resolveModelName(sel), nodes: e.cellNnodes(cell, sel), verified: e.cellVerifyStatus(cell, sel),
          pd: !!cell.pd, redirect: !!cell.redirect, command: cell.redirect ? null : e.renderCommand(cell, sel, ph, "python") });
      } catch (x) { row.error = x.message; }
      out.push(row);
    }
  } catch (x) { failed.push([name, x.message]); }
}
process.stdout.write(JSON.stringify({ configs: pages.size, failed, rows: out }));
