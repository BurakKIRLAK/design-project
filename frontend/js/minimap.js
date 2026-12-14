/** Top-down shelf mini-map controller with pointer drag positioning. */

import { EXPIRY_STATUS, PRODUCT_POS_LIMITS, UI_TIMERS } from "./constants.js";
import {
  clamp,
  formatPosCoord,
  getProductCoords,
  getProductExpiryInfo,
  getProductSlotLabel,
} from "./helpers.js";

function getExpiryCssClass(status) {
  if (status === EXPIRY_STATUS.EXPIRED) {
    return "is-expired";
  }
  if (status === EXPIRY_STATUS.SOON) {
    return "is-soon";
  }
  return "is-ok";
}

/** Manage shelf front/back product pin mini-map. */
export class ShelfMinimapController {
  constructor(elements, callbacks) {
    this._boardEl = elements.boardEl;
    this._pinsEl = elements.pinsEl;
    this._statusEl = elements.statusEl;
    this._swapBtnEl = elements.swapBtnEl;

    this._getSelectedShelf = callbacks.getSelectedShelf;
    this._getSelectedProductId = callbacks.getSelectedProductId;
    this._isLocked = callbacks.isLocked;
    this._onSelectProduct = callbacks.onSelectProduct;
    this._onCommitPosition = callbacks.onCommitPosition;
    this._onSwapFrontBack = callbacks.onSwapFrontBack;

    this._bindBoardEvents();
  }

  /** Render pins and status for active shelf. */
  render(shelf) {
    const products = shelf?.products || [];
    const locked = this._isLocked();

    this._pinsEl.textContent = "";
    this._swapBtnEl.disabled = locked || products.length === 0;

    if (products.length === 0) {
      this._statusEl.textContent = "No items on this shelf yet. Add one to place it on the map.";
      return;
    }

    let selectedId = this._getSelectedProductId();
    if (!products.some((item) => item.product_id === selectedId)) {
      selectedId = products[0].product_id;
      this._onSelectProduct(selectedId, { rerenderList: false });
    }

    products.forEach((product, idx) => {
      const { posX, posY } = getProductCoords(product);
      const expiryInfo = getProductExpiryInfo(product.expiration_date);
      const pin = document.createElement("button");
      pin.type = "button";
      pin.className = `minimap-pin ${getExpiryCssClass(expiryInfo.status)}`;
      if (product.product_id === selectedId) {
        pin.classList.add("is-selected");
      }
      pin.style.left = `${posX * PRODUCT_POS_LIMITS.PRECISION_SCALE}%`;
      pin.style.top = `${posY * PRODUCT_POS_LIMITS.PRECISION_SCALE}%`;
      pin.textContent = String(idx + 1);
      pin.setAttribute("aria-label", `${product.name} (${getProductSlotLabel(posX, posY)})`);
      pin.title = `${product.name} · ${getProductSlotLabel(posX, posY)}`;
      pin.disabled = locked;

      this._bindPinPointerDrag(pin, shelf, product);
      this._pinsEl.appendChild(pin);
    });

    const selected = products.find((item) => item.product_id === selectedId);
    if (selected) {
      const { posX: sx, posY: sy } = getProductCoords(selected);
      this._statusEl.textContent =
        `Selected: ${selected.name} · ${getProductSlotLabel(sx, sy)} (${sx}, ${sy})`;
    }
  }

  /** Convert client pointer position to clamped relative coords. */
  computeBoardPosition(clientX, clientY, boardRect = null) {
    const rect = boardRect || this._boardEl.getBoundingClientRect();
    const rawX = (clientX - rect.left) / Math.max(1, rect.width);
    const rawY = (clientY - rect.top) / Math.max(1, rect.height);
    return {
      posX: formatPosCoord(
        clamp(rawX, PRODUCT_POS_LIMITS.PIN_CLAMP_MIN, PRODUCT_POS_LIMITS.PIN_CLAMP_MAX)
      ),
      posY: formatPosCoord(
        clamp(rawY, PRODUCT_POS_LIMITS.PIN_CLAMP_MIN, PRODUCT_POS_LIMITS.PIN_CLAMP_MAX)
      ),
    };
  }

  _bindBoardEvents() {
    this._swapBtnEl.addEventListener("click", () => {
      this._onSwapFrontBack();
    });

    this._boardEl.addEventListener("click", (evt) => {
      if (
        this._isLocked() ||
        (evt.target instanceof Element && evt.target.closest(".minimap-pin"))
      ) {
        return;
      }
      const shelf = this._getSelectedShelf();
      if (!shelf || !(shelf.products || []).length) {
        return;
      }
      const selectedId = this._getSelectedProductId();
      const targetProduct =
        shelf.products.find((item) => item.product_id === selectedId) || shelf.products[0];
      const next = this.computeBoardPosition(evt.clientX, evt.clientY);
      const { posX: prevX, posY: prevY } = getProductCoords(targetProduct);
      this._onCommitPosition(shelf, targetProduct, next.posX, next.posY, prevX, prevY);
    });
  }

  _bindPinPointerDrag(pin, shelf, product) {
    let startClientX = 0;
    let startClientY = 0;
    let hasMoved = false;
    let cachedBoardRect = null;
    let { posX: latestX, posY: latestY } = getProductCoords(product);
    const origX = latestX;
    const origY = latestY;

    pin.addEventListener("pointerdown", (evt) => {
      if (this._isLocked()) {
        return;
      }
      evt.stopPropagation();
      startClientX = evt.clientX;
      startClientY = evt.clientY;
      hasMoved = false;
      cachedBoardRect = this._boardEl.getBoundingClientRect();
      this._onSelectProduct(product.product_id, { rerenderList: false });
      pin.setPointerCapture(evt.pointerId);
    });

    pin.addEventListener("pointermove", (evt) => {
      if (!pin.hasPointerCapture(evt.pointerId)) {
        return;
      }
      const wasMoving = hasMoved;
      if (!wasMoving) {
        const dist = Math.hypot(evt.clientX - startClientX, evt.clientY - startClientY);
        if (dist > UI_TIMERS.MINIMAP_DRAG_THRESHOLD_PX) {
          hasMoved = true;
        }
      }
      if (!hasMoved) {
        return;
      }
      const next = this.computeBoardPosition(evt.clientX, evt.clientY, cachedBoardRect);
      const coordsChanged = next.posX !== latestX || next.posY !== latestY;
      if (!coordsChanged && wasMoving) {
        return;
      }
      latestX = next.posX;
      latestY = next.posY;
      if (coordsChanged) {
        pin.style.left = `${latestX * PRODUCT_POS_LIMITS.PRECISION_SCALE}%`;
        pin.style.top = `${latestY * PRODUCT_POS_LIMITS.PRECISION_SCALE}%`;
      }
      this._statusEl.textContent =
        `Moving: ${product.name} · ${getProductSlotLabel(latestX, latestY)} (${latestX}, ${latestY})`;
    });

    const finishDrag = async (evt) => {
      if (!pin.hasPointerCapture(evt.pointerId)) {
        return;
      }
      cachedBoardRect = null;
      pin.releasePointerCapture(evt.pointerId);
      if (!hasMoved) {
        this._onSelectProduct(product.product_id, { rerenderList: true });
        return;
      }
      await this._onCommitPosition(shelf, product, latestX, latestY, origX, origY);
    };

    pin.addEventListener("pointerup", finishDrag);
    pin.addEventListener("pointercancel", () => {
      cachedBoardRect = null;
      pin.style.left = `${origX * PRODUCT_POS_LIMITS.PRECISION_SCALE}%`;
      pin.style.top = `${origY * PRODUCT_POS_LIMITS.PRECISION_SCALE}%`;
      this.render(shelf);
    });
  }
}