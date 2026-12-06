// Read pinned SGLang snippets as syntax. Never import or run their JSX.
import { execFileSync } from "node:child_process";
import { createRequire } from "node:module";

const require = createRequire(new URL("../tools/model-catalog/package.json", import.meta.url));
const { parse } = require("@babel/parser");
const [root, revision] = process.argv.slice(2);
const snippetsRoot = "docs/src/snippets/";
const cookbookRoot = "docs/cookbook/";
const modelId = /^[\w][\w.-]*\/[\w][\w.-]*$/;
const modelFields = /^(model(?:[-_]?names?|[-_]?ids?|[-_]?paths?|of|byquant|map|repo|configs?|checkpoints?)?|checkpoints|hf(?:model|repo)(?:id)?|repo_id)$/i;
const flags = /--(?:model-path|model|reasoning-parser|tool-call-parser|speculative-[\w.-]+|(?:enable|disable)-lora|lora(?:-[\w-]+)?)(?=[\s=]|$)/;
const metaKeys = new Set(["loc", "start", "end", "extra", "comments", "leadingComments", "trailingComments", "innerComments", "tokens", "errors"]);

function isLiteral(node) {
  return node?.type === "StringLiteral" || (node?.type === "TemplateLiteral" && node.expressions.length === 0);
}

function git(...args) {
  return execFileSync("git", ["--no-replace-objects", "-C", root, ...args], { encoding: "utf8", maxBuffer: 16 * 1024 * 1024 });
}

function walk(node, visit, parents = []) {
  if (!node?.type) return;
  visit(node, parents);
  const next = [...parents, node];
  for (const [key, value] of Object.entries(node)) {
    if (metaKeys.has(key)) continue;
    if (Array.isArray(value)) value.forEach(child => walk(child, visit, next));
    else if (typeof value === "object") walk(value, visit, next);
  }
}

function field(node) {
  if (node?.type === "ObjectProperty") return node.key.value ?? node.key.name;
  if (node?.type === "VariableDeclarator") return node.id.name;
  return undefined;
}

function members(node, bindings, depth) {
  const objects = (entry, remaining) => {
    if (!entry || remaining < 0) return [];
    if (entry.type === "ObjectExpression") return [entry];
    if (entry.type === "Identifier") return objects(bindings.get(entry.name), remaining - 1);
    if (entry.type === "MemberExpression") return members(entry, bindings, remaining - 1)
      .flatMap(value => objects(value, remaining - 1));
    return [];
  };
  const keys = node.computed ? literals(node.property, bindings, false, 7 - depth + 1) : [node.property.name];
  return objects(node.object, depth).flatMap(object => object.properties)
    .filter(property => !keys.length || keys.includes(field(property))).map(property => property.value);
}

// Resolve finite string alternatives used by model tables and flag arguments.
// Unknown JS remains unknown, including interpolations driven by user input.
function literals(node, bindings, searchObjects = false, depth = 0) {
  if (!node || depth > 7) return [];
  const read = (child, objects = searchObjects) => literals(child, bindings, objects, depth + 1);
  switch (node.type) {
    case "StringLiteral": return [node.value];
    case "NumericLiteral": return [String(node.value)];
    case "LogicalExpression": return node.operator === "||" || node.operator === "??" ? [...read(node.left), ...read(node.right)] : [];
    case "Identifier": return read(bindings.get(node.name));
    case "ConditionalExpression": return [...read(node.consequent), ...read(node.alternate)];
    case "BinaryExpression": return node.operator === "+" ? read(node.left).flatMap(left => read(node.right).map(right => left + right)).slice(0, 64) : [];
    case "TemplateLiteral": {
      let result = [node.quasis[0].value.cooked ?? ""];
      for (const [index, expression] of node.expressions.entries()) {
        const parts = read(expression);
        result = result.flatMap(prefix => (parts.length ? parts : ["{{dynamic}}"])
          .map(part => prefix + part + (node.quasis[index + 1].value.cooked ?? ""))).slice(0, 64);
      }
      return result;
    }
    case "ArrowFunctionExpression": return read(node.body);
    case "CallExpression": return node.callee.type === "Identifier" ? read(bindings.get(node.callee.name)) : [];
    case "MemberExpression": return members(node, bindings, 7 - depth).flatMap(value => read(value));
    case "ObjectExpression": return searchObjects ? node.properties.flatMap(property => read(property.value)) : [];
    case "ArrayExpression": return searchObjects ? node.elements.flatMap(element => read(element)) : [];
    default: return [];
  }
}

function scan(source) {
  const ast = parse(source, { sourceType: "module", plugins: ["jsx"] });
  const bindings = new Map(), duplicates = new Set(), candidates = new Map(), groups = new Map();
  walk(ast, node => {
    if (node.type !== "VariableDeclarator" || !node.id.name) return;
    const name = node.id.name;
    if (bindings.has(name)) duplicates.add(name);
    bindings.set(name, node.init);
  });
  duplicates.forEach(name => bindings.delete(name));
  const resolved = node => [...new Set(literals(node, bindings))];
  const claim = (text, line, selector, derived = false) => {
    if (!modelId.test(text) || text.includes("{{")) return;
    const key = [text.toLowerCase(), selector || ""].join("|");
    if (!candidates.has(key) || !derived) candidates.set(key, {
      model_id: text, line, ...(selector ? { selector } : {}), ...(derived ? { derived } : {}),
    });
  };
  const expressions = new WeakSet();
  const emit = (nodes, astNode, parents) => {
    if (!nodes.some(node => resolved(node).some(value => flags.test(value)))) return;
    const tokens = nodes.map(node => resolved(node));
    for (const node of nodes) if (node) expressions.add(node);
    const condition = parents.findLast(parent => parent.type === "IfStatement" || parent.type === "ConditionalExpression");
    const cell = parents.findLast(parent => parent.type === "ObjectExpression" && parent.properties.some(property => field(property) === "match"));
    const cellMatch = cell?.properties.find(property => field(property) === "match")?.value;
    const test = condition && source.slice(condition.test.start, condition.test.end);
    const when = test ? (condition.alternate && astNode.start >= condition.alternate.start ? `!(${test})` : test)
      : cellMatch ? source.slice(cellMatch.start, cellMatch.end) : undefined;
    const literalModels = nodes.filter(isLiteral).flatMap(node => resolved(node));
    const row = { line: astNode.loc.start.line, tokens, literal_models: literalModels,
      ...(when && when.length <= 220 ? { when } : {}) };
    groups.set(JSON.stringify(row), row);
  };
  walk(ast, (node, parents) => {
    const property = field(node);
    const lineage = parents.map(field);
    const value = node.value?.type ? node.value : node.init;
    if (property && modelFields.test(property)) {
      const nodeValue = value?.type === "ObjectExpression" ? value : null;
      if (nodeValue && /^(modelnames|modelpaths|modelmap|modelbyquant)$/i.test(property)) {
        for (const item of nodeValue.properties) {
          for (const id of literals(item.value, bindings, true)) claim(id, item.loc.start.line, field(item), !isLiteral(item.value));
        }
      } else if (!lineage.some(name => /benchmark|speculative|draft|lora/i.test(name ?? ""))) {
        for (const id of literals(value, bindings)) claim(id, node.loc.start.line, undefined, !isLiteral(value));
      }
    }
    if (node.type === "StringLiteral" && lineage.some(name => name && modelFields.test(name)) &&
        !lineage.some(name => /benchmark|speculative|draft|lora/i.test(name ?? ""))) {
      const parent = parents.at(-1);
      if (parent?.key !== node) claim(node.value, node.loc.start.line);
    }
    if (node.type === "AssignmentExpression" && modelFields.test(node.left.name ?? "")) {
      for (const id of resolved(node.right)) claim(id, node.loc.start.line, undefined, !isLiteral(node.right));
    }
    if (node.type === "ArrayExpression") emit(node.elements, node, parents);
    else if (node.type === "CallExpression" && ["push", "concat"].includes(node.callee.property?.name)) emit(node.arguments, node, parents);
    else if (["StringLiteral", "TemplateLiteral", "BinaryExpression"].includes(node.type) && !expressions.has(node)) emit([node], node, parents);
  });
  return { candidates: [...candidates.values()], flag_groups: [...groups.values()] };
}

const paths = git("ls-tree", "-r", "--name-only", "-z", revision, "--", snippetsRoot, cookbookRoot).split("\0");
const sources = paths.filter(path => path.startsWith(snippetsRoot) && path.endsWith(".jsx"));
const cookbookPages = paths.filter(path => path.startsWith(cookbookRoot) && path.endsWith(".mdx"));
const pages = {};
for (const path of cookbookPages) {
  const source = git("show", `${revision}:${path}`);
  for (const match of source.matchAll(/['"]\/?src\/snippets\/([^'"\n]+\.jsx)['"]/g)) {
    const snippet = snippetsRoot + match[1];
    if ((snippet.startsWith(snippetsRoot + "configs/") || snippet.startsWith(snippetsRoot + "autoregressive/")) && !snippet.includes("benchmark")) {
      (pages[snippet] ??= []).push(path);
    }
  }
}
const rows = [];
for (const path of sources) {
  const relative = path.slice(snippetsRoot.length);
  const deployment = (relative.startsWith("configs/") || relative.startsWith("autoregressive/")) &&
    !relative.includes("benchmark") && !relative.endsWith("popular-models.jsx");
  const supplementary = relative.startsWith("agentx/") || relative === "diffusion/model-catalog.jsx";
  if (!deployment && !supplementary) continue;
  try {
    rows.push({ path, supplementary, pages: [...new Set(pages[path] ?? [])], ...scan(git("show", `${revision}:${path}`)) });
  } catch (error) {
    throw new Error(`${path}: ${error.message}`, { cause: error });
  }
}
process.stdout.write(JSON.stringify({ snippet_files: sources.length, cookbook_pages: cookbookPages, rows }));
