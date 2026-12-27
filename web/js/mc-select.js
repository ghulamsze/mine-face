// Custom icon-enabled Minecraft dropdown (replaces icon-less native <select> so icons,
// color swatches, hover live-preview, keyboard nav & Minecraft cursor all match desktop 1:1).

import { Sound } from "./assets.js";

const allInstances = new Set();
let openInstance = null;

export function closeAllDropdowns() {
  if (openInstance) openInstance.close();
}

export function isAnyDropdownOpen() {
  return openInstance !== null;
}

if (typeof window !== "undefined") {
  window.addEventListener("pointerdown", (e) => {
    if (!openInstance) return;
    if (!openInstance.root.contains(e.target) && !openInstance.menu.contains(e.target)) {
      openInstance.close(true);
    }
  });
  window.addEventListener("resize", () => closeAllDropdowns());
}

export class McSelect {
  constructor(rootEl, { onChange = null, onHover = null } = {}) {
    this.root = rootEl;
    this.onChange = onChange;
    this.onHover = onHover;
    this.items = [];
    this.value = "";
    this._hoverIdx = -1;
    this._isOpen = false;
    this._lastCloseMs = 0;

    this.root.innerHTML = "";
    this.trigger = document.createElement("button");
    this.trigger.type = "button";
    this.trigger.className = "mc-dd-trigger";

    this.icoEl = document.createElement("img");
    this.icoEl.className = "mc-dd-ico hidden";
    this.icoEl.alt = "";

    this.lblEl = document.createElement("span");
    this.lblEl.className = "mc-dd-lbl";

    this.caretEl = document.createElement("span");
    this.caretEl.className = "mc-dd-caret";
    this.caretEl.textContent = "▼";

    this.trigger.append(this.icoEl, this.lblEl, this.caretEl);
    this.root.appendChild(this.trigger);

    this.menu = document.createElement("div");
    this.menu.className = "mc-dd-menu hidden";
    document.body.appendChild(this.menu);

    this.trigger.addEventListener("click", (e) => {
      e.stopPropagation();
      Sound.playClick();
      if (this._isOpen) this.close();
      else this.open();
    });

    this.trigger.addEventListener("keydown", (e) => {
      if (this._isOpen) {
        if (e.key === "ArrowDown") {
          e.preventDefault();
          e.stopPropagation();
          this._moveHover(1);
        } else if (e.key === "ArrowUp") {
          e.preventDefault();
          e.stopPropagation();
          this._moveHover(-1);
        } else if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          e.stopPropagation();
          if (this._hoverIdx >= 0 && this._hoverIdx < this.items.length) {
            this._choose(this.items[this._hoverIdx].value);
          } else {
            this.close();
          }
        } else if (e.key === "Escape") {
          e.preventDefault();
          e.stopPropagation();
          this.close(true);
        }
      } else if (e.key === "Enter" || e.key === " ") {
        if (performance.now() - this._lastCloseMs < 220) {
          e.preventDefault();
          e.stopPropagation();
          return;
        }
        e.preventDefault();
        e.stopPropagation();
        Sound.playClick();
        this.open();
      }
    });

    allInstances.add(this);
  }

  setItems(items) {
    this.items = items.map((it) => ({
      value: String(it.value),
      label: String(it.label),
      icon: it.icon || "",
    }));
    if (!this.items.some((i) => i.value === this.value)) {
      this.value = this.items[0]?.value || "";
    }
    this._renderTrigger();
    if (this._isOpen) this._renderMenu();
  }

  setValue(val, silent = true) {
    const s = String(val);
    if (!this.items.some((i) => i.value === s)) return;
    this.value = s;
    this._renderTrigger();
    if (!silent && this.onChange) this.onChange(this.value);
  }

  getValue() {
    return this.value;
  }

  _renderTrigger() {
    const cur = this.items.find((i) => i.value === this.value) || this.items[0];
    if (!cur) return;
    this.lblEl.textContent = cur.label;
    if (cur.icon) {
      this.icoEl.src = cur.icon;
      this.icoEl.classList.remove("hidden");
    } else {
      this.icoEl.classList.add("hidden");
    }
  }

  _renderMenu() {
    this.menu.innerHTML = "";
    this.items.forEach((it, idx) => {
      const row = document.createElement("div");
      row.className = "mc-dd-opt";
      if (it.value === this.value) row.classList.add("selected");
      if (idx === this._hoverIdx) row.classList.add("highlighted");
      if (it.icon) {
        const img = document.createElement("img");
        img.className = "mc-dd-ico";
        img.src = it.icon;
        img.alt = "";
        row.appendChild(img);
      }
      const sp = document.createElement("span");
      sp.textContent = it.label;
      row.appendChild(sp);

      row.addEventListener("pointerenter", () => {
        this._hoverIdx = idx;
        this._syncHighlight();
        if (this.onHover) this.onHover(it.value);
      });
      row.addEventListener("pointerdown", (e) => {
        e.preventDefault();
        e.stopPropagation();
        this._choose(it.value);
      });
      this.menu.appendChild(row);
    });
  }

  _syncHighlight() {
    const rows = this.menu.children;
    for (let i = 0; i < rows.length; i++) {
      rows[i].classList.toggle("highlighted", i === this._hoverIdx);
    }
    if (rows[this._hoverIdx]) {
      rows[this._hoverIdx].scrollIntoView({ block: "nearest" });
    }
  }

  _moveHover(delta) {
    if (!this.items.length) return;
    this._hoverIdx = (this._hoverIdx + delta + this.items.length) % this.items.length;
    this._syncHighlight();
    if (this.onHover) this.onHover(this.items[this._hoverIdx].value);
  }

  _choose(val) {
    Sound.playClick();
    this.value = String(val);
    this._renderTrigger();
    this.close(false);
    if (this.onChange) this.onChange(this.value);
  }

  open() {
    if (openInstance && openInstance !== this) openInstance.close();
    this._isOpen = true;
    openInstance = this;
    this.root.classList.add("open");
    this._hoverIdx = Math.max(0, this.items.findIndex((i) => i.value === this.value));
    this._renderMenu();

    const r = this.trigger.getBoundingClientRect();
    this.menu.style.minWidth = `${Math.round(r.width)}px`;
    this.menu.classList.remove("hidden");

    const mh = Math.min(220, this.menu.scrollHeight + 4);
    const spaceBelow = window.innerHeight - r.bottom - 8;
    const top = spaceBelow >= mh || spaceBelow >= r.top ? r.bottom + 2 : Math.max(8, r.top - mh - 2);
    const left = Math.min(window.innerWidth - r.width - 8, Math.max(8, r.left));
    this.menu.style.left = `${Math.round(left)}px`;
    this.menu.style.top = `${Math.round(top)}px`;
    this._syncHighlight();
  }

  close(revertHover = false) {
    if (!this._isOpen) return;
    this._isOpen = false;
    this._lastCloseMs = performance.now();
    this.root.classList.remove("open");
    this.menu.classList.add("hidden");
    if (openInstance === this) openInstance = null;
    if (revertHover && this.onHover) this.onHover(this.value);
  }
}
