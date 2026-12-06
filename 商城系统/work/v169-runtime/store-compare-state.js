const key = "shopfaq:compare-bench:v1";
const returnKey = "shopfaq:compare-return:v1";

export function readComparison() {
  try {
    const ids = JSON.parse(sessionStorage.getItem(key) || "[]");
    return Array.isArray(ids) ? [...new Set(ids.filter(id => typeof id === "string"))].slice(0,3) : [];
  } catch { return []; }
}

export function saveComparison(ids) {
  try { sessionStorage.setItem(key,JSON.stringify(ids.slice(0,3))); } catch {}
}

export function readCompareReturn() {
  try { return JSON.parse(sessionStorage.getItem(returnKey)); } catch { return null; }
}

export function saveCompareReturn(anchor) {
  try {
    if (anchor) sessionStorage.setItem(returnKey,JSON.stringify(anchor));
    else sessionStorage.removeItem(returnKey);
  } catch {}
}

export function normalLinkClick(event) {
  return !event.defaultPrevented && event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey;
}

export function shopRoute(value) {
  const url = localRoute(value,["/","/shop"]);
  url?.searchParams.delete("comparison");
  return url;
}

export function compareRoute(value) {
  return localRoute(value,["/compare"]);
}

function localRoute(value, paths) {
  if (typeof value !== "string" || !value || value.length > 4000) return null;
  try {
    const url = new URL(value,location.origin);
    return url.origin === location.origin && paths.includes(url.pathname) ? url : null;
  } catch { return null; }
}

export function relativeRoute(url) { return url.pathname + url.search + url.hash; }

export function comparisonLink(ids, from = location.href, candidate = "") {
  const url = new URL("/compare",location.origin);
  const shortlist = [...new Set(ids)].slice(0,3);
  for (const id of shortlist) url.searchParams.append("sku",id);
  const shop = shopRoute(from);
  if (shop) url.searchParams.set("shop",relativeRoute(shop));
  if (candidate) {
    url.searchParams.set("add",candidate);
    const previous = compareRoute(new URL(from,location.origin).searchParams.get("comparison"));
    const priorIds = previous?.searchParams.getAll("sku");
    if (priorIds?.length === shortlist.length && shortlist.every((id,index)=>id === priorIds[index]) &&
        previous.searchParams.get("diff") === "1") url.searchParams.set("diff","1");
  }
  return relativeRoute(url);
}
