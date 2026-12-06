export const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
const running = new WeakMap();
const phases = {
  results: {ms:180, frames:[{opacity:.6,transform:"translateY(3px)"},{opacity:1,transform:"translateY(0)",offset:.82},{opacity:1,transform:"translateY(0)"}]},
  photo: {ms:220, frames:[{opacity:.55,transform:"translateY(2px)"},{opacity:1,transform:"translateY(0)"}]},
  backdrop: {ms:260, frames:[{opacity:.94},{opacity:1}]},
  event: {ms:330, frames:[{opacity:.55,transform:"translateY(5px)"},
    {opacity:1,transform:"translateY(0)",offset:.62},{opacity:1,transform:"translateY(0)"}]},
  confirm: {ms:430, frames:[{transform:"scale(1)"},
    {transform:"scale(1.025)",offset:.38},{transform:"scale(1.025)",offset:.55},{transform:"scale(1)"}]},
};
export function playMotion(target, kind) {
  if (!target || reducedMotion.matches || typeof target.animate !== "function") return;
  running.get(target)?.cancel();
  const scene = phases[kind];
  if (!scene) return;
  const action = target.animate(scene.frames,{duration:scene.ms,easing:"cubic-bezier(.2,0,0,1)"});
  running.set(target,action);
  action.finished.catch(() => {}).then(() => {
    if (running.get(target) === action) running.delete(target);
  });
  return action;
}

export function setupAmbientMotion(catalogue) {
  const paint = () => {
    document.body.toggleAttribute("data-ambient-paused",document.hidden);
  };
  document.addEventListener("visibilitychange",paint);
  paint();
  if (!catalogue || !window.IntersectionObserver) return () => {};
  const observer = new IntersectionObserver(entries => {
    for (const entry of entries) {
      entry.target.toggleAttribute("data-photo-in-view",entry.intersectionRatio >= .005);
    }
  },{threshold:.005});
  catalogue.setAttribute("data-observe-photo-motion","");
  return () => {
    observer.disconnect();
    for (const picture of catalogue.querySelectorAll(".store-card .media img")) observer.observe(picture);
  };
}
