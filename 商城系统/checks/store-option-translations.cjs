// Generate the consultation aliases from the labels actually shown in a running storefront.
const fs = require("node:fs/promises");
const path = require("node:path");

const output = path.join(__dirname, "..", "work", "v169-runtime", "store-option-translations.json");
const localModule = path.join(path.dirname(output), "store-locale.js");

async function run() {
  const [origin = "http://127.0.0.1:8768", mode = "--check"] = process.argv.slice(2);
  if (!["--check", "--write"].includes(mode)) throw new Error("Expected --check or --write");
  const read = async pathname => {
    const response = await fetch(new URL(pathname, origin),{headers:{"Accept-Encoding":"identity"}});
    if (!response.ok) throw new Error(`${pathname} returned ${response.status}`);
    return response;
  };
  const [catalogue, locale] = await Promise.all([
    read("/api/store/catalogue"),
    mode === "--write" ? fs.readFile(localModule,"utf8") : read("/store-locale.js").then(response=>response.text())
  ]);
  const {products} = await catalogue.json();
  const encodedModule = Buffer.from(locale).toString("base64");
  const {displayAttribute} = await import(`data:text/javascript;base64,${encodedModule}`);
  const translations = new Map();
  for (const product of products) {
    for (const variant of product.variants) {
      for (const [axis, raw] of Object.entries(variant.attributes)) {
        const localized = displayAttribute(axis, raw);
        if (localized === raw) continue;
        if (!translations.has(axis)) translations.set(axis, new Map());
        translations.get(axis).set(raw, localized);
      }
    }
  }
  const sortEntries = map => [...map].sort(([left], [right]) => left < right ? -1 : Number(left > right));
  const content = JSON.stringify(Object.fromEntries(sortEntries(translations).map(([axis, values]) =>
    [axis, Object.fromEntries(sortEntries(values))])), null, 2) + "\n";
  if (mode === "--write") await fs.writeFile(output, content);
  else if ((await fs.readFile(output, "utf8")).replace(/\r\n/g, "\n") !== content) {
    throw new Error("Storefront option labels changed. Run this check with --write and update the package hashes.");
  }
  const labels = [...translations.values()].reduce((count, values) => count + values.size, 0);
  console.log(`Verified ${labels} option labels across ${products.length} products`);
}

run().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
