const pageSize = 30;
const normalize = value => value.normalize("NFKC").trim().toLowerCase();
const noPictures = new Map();
const noRecords = new Map();

export function distinctOptionPictures(pictures) {
  const candidates = [...pictures].filter(([value,picture]) => value && picture)
    .map(([value,picture]) => [value,typeof picture === "string" ? picture : picture.url || picture.cover]);
  const counts = new Map();
  for (const [,url] of candidates) counts.set(url,(counts.get(url) || 0) + 1);
  return new Map(candidates.filter(([,url]) => url && counts.get(url) === 1));
}

export function optionPicture(source, eager = false) {
  const picture = typeof source === "string" ? {url:source} : source || {};
  const first = picture.url || picture.cover;
  if (!first) return document.createDocumentFragment();
  const original = new URL(first,location.origin);
  const url = new URL(original);
  if (url.origin !== location.origin) url.searchParams.set("width","144");
  const available = [...new Set([url.href,original.href,
    picture.cover && new URL(picture.cover,location.origin).href].filter(Boolean))];
  const frame = document.createElement("span");
  frame.className = "option-picture";
  frame.setAttribute("aria-hidden","true");
  const image = document.createElement("img");
  image.alt = "";
  image.loading = eager ? "eager" : "lazy";
  image.decoding = "async";
  let next = 1;
  image.addEventListener("error",() => {
    if (next < available.length) image.src = available[next++];
    else frame.remove();
  });
  image.src = available[0];
  frame.append(image);
  return frame;
}

export function setupImageChoices() {
  const dialog = document.getElementById("image-choices");
  const title = document.getElementById("image-choices-title");
  const search = document.getElementById("image-choices-search");
  const stock = document.getElementById("image-choices-stock");
  const status = document.getElementById("image-choices-status");
  const list = document.getElementById("image-choices-list");
  const scroll = list.parentElement;
  const more = document.getElementById("image-choices-more");
  const states = new WeakMap();
  let active, shown, opener;

  function paintSelected(state) {
    const picture = state.inlinePicture && state.pictures.get(state.control.value);
    state.preview.replaceChildren(...(picture ? [optionPicture(picture)] : []));
  }

  function render() {
    const term = normalize(search.value);
    const tokens = term.split(/\s+/u).filter(Boolean);
    const entries = [...active.control.options].filter(option => {
      if (option.hidden) return false;
      const record = active.records.get(option.value);
      if (!record) return normalize(option.label).includes(term);
      if (stock.checked && !record.inStock) return false;
      if (!tokens.length) return true;
      const terms = record.terms.join(" ").normalize("NFKC").toLowerCase();
      return tokens.every(token => /^\d+(?:\.\d+)?$/u.test(token) ?
        terms.split(/[^\p{L}\p{N}.]+/u).includes(token) : terms.includes(token));
    });
    const selectedIndex = entries.findIndex(option => option.selected);
    if (!term && selectedIndex >= pageSize) {
      const [selected] = entries.splice(selectedIndex,1);
      entries.splice(1,0,selected);
    }
    status.hidden = entries.length > 0 && !active.records.size;
    status.textContent = entries.length ?
      (active.records.size ? entries.length + " 种规格" : "") : "没有符合的选项。";
    more.hidden = entries.length <= shown;
    list.replaceChildren(...entries.slice(0,shown).map(option => {
      const choice = document.createElement("button");
      choice.type = "button";
      choice.className = "image-choice";
      choice.dataset.value = option.value;
      choice.disabled = option.disabled;
      choice.setAttribute("aria-pressed",String(option.selected));
      const label = document.createElement("span");
      const record = active.records.get(option.value);
      label.textContent = record?.name || option.label;
      if (record) {
        const availability = document.createElement("span");
        availability.className = "choice-availability";
        availability.dataset.available = String(record.inStock);
        availability.textContent = record.stockLabel;
        label.append(availability);
      }
      const picture = active.pictures.get(option.value);
      if (picture) choice.append(optionPicture(picture));
      choice.append(label);
      choice.addEventListener("click",() => {
        const control = active.control;
        dialog.close();
        if (control.value !== option.value) {
          control.value = option.value;
          control.dispatchEvent(new Event("input",{bubbles:true}));
          control.dispatchEvent(new Event("change",{bubbles:true}));
        }
      });
      return choice;
    }));
  }

  function focusOption(target) {
    if (!target) return;
    target.focus({preventScroll:true});
    target.scrollIntoView({block:"nearest"});
  }

  dialog.addEventListener("keydown",event => {
    if (event.isComposing || event.altKey || event.ctrlKey || event.metaKey) return;
    const {key,target} = event;
    if (!["ArrowLeft","ArrowRight","ArrowUp","ArrowDown","Home","End","Enter"].includes(key)) return;
    const choices = [...list.children];
    const first = choices.find(choice => !choice.disabled);
    const last = choices.findLast(choice => !choice.disabled);
    if (target === search && ["ArrowDown","ArrowUp","Enter"].includes(key)) {
      if (!first) return;
      event.preventDefault();
      if (key === "Enter" && first === last && search.value.trim()) first.click();
      else focusOption(key === "ArrowUp" ? last : first);
      return;
    }
    if (target === more && key === "ArrowUp") {
      event.preventDefault();
      focusOption(last);
      return;
    }
    if (target.parentElement !== list || !["ArrowLeft","ArrowRight","ArrowUp","ArrowDown","Home","End"].includes(key)) return;
    event.preventDefault();
    if (key === "Home" || key === "End") {
      focusOption(key === "Home" ? first : last);
      return;
    }
    const columns = getComputedStyle(list).gridTemplateColumns.trim().split(/\s+/).length;
    const step = {ArrowLeft:-1,ArrowRight:1,ArrowUp:-columns,ArrowDown:columns}[key];
    let index = choices.indexOf(target) + step;
    while (choices[index]?.disabled) index += step;
    let next = choices[index];
    if (!next && key === "ArrowDown" && !more.hidden) next = more;
    if (!next && key === "ArrowUp" && !search.hidden) next = search;
    focusOption(next);
  });

  function open(state, trigger = state.control) {
    if (state.control.disabled || dialog.open) return;
    active?.control.setAttribute("aria-expanded","false");
    active = state;
    opener = trigger;
    shown = pageSize;
    title.textContent = state.title;
    dialog.toggleAttribute("data-variant-choices",Boolean(state.records.size));
    search.value = "";
    search.hidden = [...state.control.options].filter(option => !option.hidden).length <= 10;
    search.placeholder = state.records.size ? "搜索规格、品牌货号或规格编号" : "查找选项";
    stock.checked = false;
    stock.parentElement.hidden = !state.records.size;
    render();
    dialog.showModal();
    scroll.scrollTop = 0;
    state.control.setAttribute("aria-expanded","true");
    const selected = list.querySelector('button[aria-pressed="true"]:not(:disabled)');
    (search.hidden ? selected || list.querySelector("button:not(:disabled)") : search)?.focus({preventScroll:true});
  }

  function filterChoices() {
    shown = pageSize;
    render();
    scroll.scrollTop = 0;
  }
  search.addEventListener("input",filterChoices);
  stock.addEventListener("change",filterChoices);
  more.addEventListener("click",() => {
    const previous = shown;
    shown += pageSize;
    render();
    const options = [...list.children];
    focusOption(options.slice(previous).find(choice => !choice.disabled) ||
      options.slice(0,previous).findLast(choice => !choice.disabled) || dialog.querySelector("header button"));
  });
  dialog.addEventListener("close",() => {
    if (dialog.open) return;
    active?.control.setAttribute("aria-expanded","false");
    if (opener?.isConnected && !opener.disabled) opener.focus({preventScroll:true});
    opener = undefined;
    active = undefined;
    list.replaceChildren();
  });

  return (control, heading, pictures = noPictures, {inlinePicture = true, records = noRecords} = {}) => {
    let state = states.get(control);
    if (!state) {
      const wrapper = document.createElement("span");
      wrapper.className = "visual-select";
      const preview = document.createElement("span");
      preview.className = "visual-select-preview";
      control.before(wrapper);
      wrapper.append(preview,control);
      control.setAttribute("aria-haspopup","dialog");
      control.setAttribute("aria-controls",dialog.id);
      control.setAttribute("aria-expanded","false");
      state = {control,preview};
      states.set(control,state);
      control.addEventListener("pointerdown",event => {
        if (event.button !== 0) return;
        event.preventDefault();
      });
      control.addEventListener("click",event => {
        event.preventDefault();
        control.focus({preventScroll:true});
        open(state);
      });
      control.addEventListener("keydown",event => {
        if (!["Enter"," ","ArrowUp","ArrowDown","F4"].includes(event.key)) return;
        event.preventDefault();
        open(state);
      });
      control.addEventListener("change",() => paintSelected(state));
    }
    state.title = heading;
    state.inlinePicture = inlinePicture;
    state.records = records;
    state.pictures = distinctOptionPictures([...control.options].filter(option => !option.hidden && !option.disabled)
      .map(option => [option.value,pictures.get(option.value)]));
    paintSelected(state);
    if (active === state && dialog.open) {
      const focused = document.activeElement;
      const focusedValue = list.contains(focused) ? focused.dataset.value : undefined;
      render();
      if (focusedValue !== undefined) focusOption([...list.children].find(choice =>
        choice.dataset.value === focusedValue && !choice.disabled) ||
        (!search.hidden ? search : list.querySelector("button:not(:disabled)")) || dialog.querySelector("header button"));
      if (focused === more && more.hidden) focusOption(list.querySelector("button:not(:disabled)") || dialog.querySelector("header button"));
    }
    return trigger => open(state,trigger);
  };
}
