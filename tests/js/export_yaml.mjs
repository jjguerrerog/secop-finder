// Exports own searches to YAML with site/my-searches.js and matches them in
// JavaScript, so pytest can compare with load_config (tests/test_my_searches.py).
// Usage: node tests/js/export_yaml.mjs < input.json > output.json
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const M = require("../../site/matching.js");
const S = require("../../site/my-searches.js");

const { config, definitions, texts } = JSON.parse(readFileSync(0, "utf-8"));
const output = definitions.map((raw) => {
  const { definition, errors } = S.validateDefinition(raw, config.synonyms);
  if (!definition) throw new Error(JSON.stringify(errors));
  const search = S.compile(definition, config.synonyms, "own");
  return {
    name: definition.name,
    yaml: S.toYaml(definition, config),
    labels: texts.map(([title, description]) => M.matchProcess([search], title, description, []).flatMap((m) => m.labels)),
  };
});
process.stdout.write(JSON.stringify(output));
