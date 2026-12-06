import sourceStatus from "/store-product-source-status.js";

export function productSource(product, offer) {
  const url = product.source_url || "";
  const record = sourceStatus[url];
  if (record?.status === "retired" && record.sku_ids.includes(offer?.id)) {
    return {url:record.replacement_url, archived:!record.replacement_url};
  }
  return {url, archived:false};
}

export function descriptionUrl(productRoute) {
  const target = new URL(productRoute,location.href);
  const [fragment,query] = target.hash.split("?",2);
  const options = new URLSearchParams(query);
  options.set("section","description");
  target.hash = fragment + "?" + options;
  return target.pathname + target.search + target.hash;
}
