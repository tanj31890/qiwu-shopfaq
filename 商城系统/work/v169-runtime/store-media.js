import localGalleryFiles from "/store-local-photos.js";

const frontImages = new Map([
  ["RETAIL-primary-7719294828603","plaid-shirt"],
  ["RETAIL-partake-7776301088866","packaged-cookies"],
  ["RETAIL-yamazaki-7879285899351","storage-cart"],
  ["RETAIL-yamazaki-7867986018391","apto-slot-hat-rack"],
  ["RETAIL-yamazaki-7868028256343","apto-obround-black"],
  ["RETAIL-yamazaki-7867987492951","apto-obround-ivory"],
  ["RETAIL-yamazaki-7868042018903","apto-storage-11088"],
  ["RETAIL-yamazaki-7868043591767","apto-storage-10059"],
  ["RETAIL-yamazaki-7868054241367","apto-storage-10058"],
  ["RETAIL-yamazaki-7847220936791","tower-storage-7847220936791"],
  ["RETAIL-umbra-7206379749512","umbra-bellwood-bin"],
  ["RETAIL-umbra-4361820536968","umbra-estique-rack"],
  ["RETAIL-yamazaki-7763158171735","storage-drawer"],
  ["RETAIL-denman-15611183399295","hair-brush"],
  ["RETAIL-blackwing-15524720542068","blackwing"],
  ["RETAIL-keychron-9679400239193","keyboard-v5"],
  ["RETAIL-keychron-8113885184089","keyboard-q1"],
  ["RETAIL-super7-7412620755077","collectible-set"],
  ["RETAIL-eeboo-8882090705094","coloring-book"],
  ["RETAIL-lezyne-9846170157301","cycle-pump"],
  ["RETAIL-gorjana-15508057587843","pendant-necklace"],
  ["RETAIL-westpaw-8457246441670","dog-toy"],
  ["RETAIL-kikkerland-8204128747577","home-tool"],
  ["RETAIL-primary-7871884001339","jogger-pants"],
  ["RETAIL-ourplace-7797200486594","ourplace-blender"],
  ["RETAIL-ourplace-8498947227842","ourplace-petite-pot"],
  ["RETAIL-ourplace-15555704094914","ourplace-titanium"],
  ["RETAIL-ourplace-15555530686658","ourplace-cookware"],
  ["RETAIL-rishi-7998067474682","rishi-white-cup"],
  ["RETAIL-eaglecreek-7706591625353","eagle-packing-set"],
  ["RETAIL-kikkerland-8204131172409","cappy-planter"]
]);

const productPhotos = new Map([
  ["RETAIL-westpaw-8457246441670",new Map([
    ["LE_Qwizl_PDP_Image_1.png","qwizl-gallery-1"],
    ["LE_Qwizl_PDP_Images_4.jpg","qwizl-gallery-2"],
    ["qwizl_bubble_pdp-3.jpg","qwizl-gallery-3"],
    ["qwizl_bubble_pdp-2.jpg","qwizl-gallery-4"]
  ])],
  ["RETAIL-primary-7719293714491",new Map([
    ["Kids-long-sleeve-popover-dress-in-plaid_lollipop-multi-plaid_P.jpg","primary-plaid-dress-red"],
    ["Kids-long-sleeve-popover-dress-in-plaid_navy-forest-plaid_P.jpg","primary-plaid-dress-navy"],
    ["Kids-long-sleeve-popover-dress-in-plaid_lollipop-multi-plaid_main.jpg","primary-plaid-dress-front"],
    ["Kids-long-sleeve-popover-dress-in-plaid_lollipop-multi-plaid_alt.jpg","primary-plaid-dress-detail"]
  ])]
]);

const localPhoto = name => "/store-thumbs/" + name + ".webp";

// Kikkerland Europe S26 catalogue, page 68, DM34: the whole mat and a doorway view.
export function withBrandCataloguePhotos(item) {
  if (item.id !== "RETAIL-kikkerland-8204129435705" ||
      item.source_url !== "https://kikkerland.com/products/fish-coir-doormat") return item;
  const front = localPhoto("fish-doormat-full");
  const entry = localPhoto("fish-doormat-entry");
  const photoCaptions = {[front]:"品牌目录 · 门垫全貌",[entry]:"品牌目录 · 玄关铺放"};
  if (/\/DM34_2\.jpg(?:\?|$)/i.test(item.image)) photoCaptions[item.image] = "品牌商品标签 · 尺寸与养护";
  return {...item,cover:front,cover_source:front,image:front,gallery:[front,entry,...item.gallery],
    photoCaptions};
}

export function previewImage(item) {
  const stem = frontImages.get(item.id);
  return stem ? localPhoto(stem) : item.cover || item.image;
}

export function variantPicture(product,sku) {
  const cover = previewImage(product);
  if (sku?.image) {
    return {url:galleryImage(product,sku.image),cover:sku.image === product.cover_source ? product.cover : undefined};
  }
  if (sku && product.category === "吊灯" && product.variants.some(other => other.image)) return null;
  const colour = sku?.attributes["颜色"];
  if (colour && product.variants.some(other => other.attributes["颜色"] && other.attributes["颜色"] !== colour)) return null;
  return cover;
}

export function galleryImage(item,url,full = false) {
  if (!url) return url;
  if (item.detail_images?.[url]) return item.detail_images[url];
  if (Object.hasOwn(localGalleryFiles,url)) return "/catalogue-details/" + localGalleryFiles[url];
  const bundled = productPhotos.get(item.id)?.get(url.split("?")[0].split("/").at(-1));
  if (bundled) return localPhoto(bundled);
  if (full) return url;
  if (item.cover_source === url && !frontImages.has(item.id)) return item.cover;
  const bundledOriginal = item.brand === "Keychron" ? item.variants.find(line => line.image)?.image : item.image;
  return frontImages.has(item.id) && url === bundledOriginal ? previewImage(item) : url;
}
