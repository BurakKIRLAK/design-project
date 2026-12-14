/** Debounced product search controller with request cancellation. */

import { EXPIRY_STATUS, UI_TIMERS } from "./constants.js";
import { getProductExpiryInfo } from "./helpers.js";

function getExpiryCssClass(status) {
  if (status === EXPIRY_STATUS.EXPIRED) {
    return "is-expired";
  }
  if (status === EXPIRY_STATUS.SOON) {
    return "is-soon";
  }
  return "is-ok";
}

/** Manage debounced product search and result dropdown. */
export class ProductSearchController {
  constructor(elements, callbacks) {
    this._wrapperEl = elements.wrapperEl;
    this._inputEl = elements.inputEl;
    this._clearBtnEl = elements.clearBtnEl;
    this._loadingPillEl = elements.loadingPillEl;
    this._resultsPanelEl = elements.resultsPanelEl;

    this._getActiveStore = callbacks.getActiveStore;
    this._fetchProducts = callbacks.fetchProducts;
    this._onResultsHighlighted = callbacks.onResultsHighlighted;
    this._onDemoStatus = callbacks.onDemoStatus;
    this._onSelectProduct = callbacks.onSelectProduct;
    this._onError = callbacks.onError;

    this._debounceTimer = null;
    this._abortController = null;

    this._bindEvents();
  }

  /** Clear input, timers, active request, and highlights. */
  clear() {
    this._cancelPending();
    this._inputEl.value = "";
    this._clearBtnEl.hidden = true;
    this._loadingPillEl.hidden = true;
    this._resultsPanelEl.hidden = true;
    this._resultsPanelEl.textContent = "";
    this._onResultsHighlighted([]);
  }

  /** Hide search result dropdown. */
  hideResults() {
    this._resultsPanelEl.hidden = true;
  }

  /** Return true when dropdown panel is visible. */
  isResultsVisible() {
    return !this._resultsPanelEl.hidden;
  }

  _cancelPending() {
    if (this._debounceTimer !== null) {
      window.clearTimeout(this._debounceTimer);
      this._debounceTimer = null;
    }
    if (this._abortController) {
      this._abortController.abort();
      this._abortController = null;
    }
  }

  _bindEvents() {
    this._inputEl.addEventListener("input", (evt) => {
      this._handleInput(evt.target.value);
    });

    this._clearBtnEl.addEventListener("click", () => {
      this.clear();
      this._inputEl.focus();
    });

    document.addEventListener("click", (evt) => {
      if (this._wrapperEl && evt.target instanceof Node && !this._wrapperEl.contains(evt.target)) {
        this.hideResults();
      }
    });
  }

  _handleInput(rawQuery) {
    const trimmed = rawQuery.trim();
    this._clearBtnEl.hidden = rawQuery.length === 0;
    this._cancelPending();

    const store = this._getActiveStore();
    if (!trimmed || !store) {
      this._loadingPillEl.hidden = true;
      this.hideResults();
      this._onResultsHighlighted([]);
      return;
    }

    this._debounceTimer = window.setTimeout(async () => {
      const controller = new AbortController();
      this._abortController = controller;
      this._loadingPillEl.hidden = false;

      try {
        const response = await this._fetchProducts(store.supermarket_id, trimmed, {
          signal: controller.signal,
        });
        if (controller.signal.aborted) {
          return;
        }
        this._onDemoStatus(response);
        const matchedProducts = response.products || [];
        this._onResultsHighlighted(matchedProducts.map((item) => item.shelf_number));
        this._renderResults(matchedProducts, trimmed);
      } catch (err) {
        if (err && err.name === "AbortError") {
          return;
        }
        this._onError(err.message || "Search failed.");
      } finally {
        if (this._abortController === controller) {
          this._loadingPillEl.hidden = true;
          this._abortController = null;
        }
      }
    }, UI_TIMERS.SEARCH_DEBOUNCE_MS);
  }

  _renderResults(products, query) {
    this._resultsPanelEl.textContent = "";

    if (!query) {
      this.hideResults();
      return;
    }
    if (products.length === 0) {
      const emptyMsg = document.createElement("div");
      emptyMsg.className = "hint-text";
      emptyMsg.textContent = `No products matching '${query}'.`;
      this._resultsPanelEl.appendChild(emptyMsg);
      this._resultsPanelEl.hidden = false;
      return;
    }

    for (const product of products) {
      const info = getProductExpiryInfo(product.expiration_date);
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "search-result-item";

      const left = document.createElement("div");
      const title = document.createElement("div");
      title.className = "search-result-title";
      title.textContent = product.name;

      const meta = document.createElement("div");
      meta.className = "search-result-meta";
      meta.textContent = `Shelf #${product.shelf_number} · ${product.barcode}`;
      left.appendChild(title);
      left.appendChild(meta);

      const badge = document.createElement("span");
      badge.className = `expiry-pill ${getExpiryCssClass(info.status)}`;
      badge.textContent = info.label;

      btn.appendChild(left);
      btn.appendChild(badge);
      btn.addEventListener("click", () => {
        this.hideResults();
        this._onSelectProduct(product);
      });

      this._resultsPanelEl.appendChild(btn);
    }
    this._resultsPanelEl.hidden = false;
  }
}