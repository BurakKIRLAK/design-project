/** Konva.js 2D store floor renderer and touch/mouse controller. */

import {
  CANVAS_CONFIG,
  EXPIRY_STATUS,
  FLOAT_TOLERANCE,
  RUNTIME_CONFIG,
  THEME_MODES,
  getThemeColors,
} from "./constants.js";
import { getShelfExpiryStatus, snapToGrid } from "./helpers.js";

function clamp(value, minVal, maxVal) {
  return Math.min(maxVal, Math.max(minVal, value));
}

function getTouchDistance(touchA, touchB) {
  return Math.hypot(touchB.clientX - touchA.clientX, touchB.clientY - touchA.clientY);
}

function getTouchCenter(touchA, touchB, containerRect) {
  return {
    x: (touchA.clientX + touchB.clientX) / CANVAS_CONFIG.CENTER_DIVISOR - containerRect.left,
    y: (touchA.clientY + touchB.clientY) / CANVAS_CONFIG.CENTER_DIVISOR - containerRect.top,
  };
}

/** Manage responsive Konva 2D floor map. */
export class StoreMapCanvas {
  constructor(container, callbacks = {}) {
    if (typeof window.Konva === "undefined") {
      throw new Error("Konva.js failed to load. Check network access and reload.");
    }
    this._container = container;
    this._theme = callbacks.theme || THEME_MODES.LIGHT;
    this._onSelectShelf = callbacks.onSelectShelf || (() => {});
    this._onOpenShelfProducts = callbacks.onOpenShelfProducts || (() => {});
    this._onCommitShelfRect = callbacks.onCommitShelfRect || (() => {});

    window.Konva.pixelRatio = Math.min(
      window.devicePixelRatio || CANVAS_CONFIG.DEFAULT_STAGE_SCALE,
      CANVAS_CONFIG.MAX_DEVICE_PIXEL_RATIO
    );
    window.Konva.dragDistance = CANVAS_CONFIG.DRAG_DISTANCE_PX;

    this._store = null;
    this._isEditMode = false;
    this._selectedShelfNumber = null;
    this._savingShelves = new Set();
    this._highlightedShelves = new Set();
    this._shelfGroups = new Map();
    this._pixelsPerMeter = CANVAS_CONFIG.DEFAULT_PIXELS_PER_METER;
    this._layerOffset = { x: 0, y: 0 };
    this._lastGridKey = null;
    this._resizeRafId = null;
    this._isPinching = false;
    this._suppressNextDragEnd = false;
    this._suppressNextTransformEnd = false;
    this._lastPinchDist = 0;
    this._lastPinchCenter = null;

    const width = Math.max(CANVAS_CONFIG.MIN_STAGE_SIZE_PX, container.clientWidth);
    const height = Math.max(CANVAS_CONFIG.MIN_STAGE_SIZE_PX, container.clientHeight);
    this._stage = new window.Konva.Stage({
      container,
      width,
      height,
      draggable: true,
    });

    const colors = getThemeColors(this._theme);

    // Separate non-interactive grid layer for fast pan/drag on mobile.
    this._gridLayer = new window.Konva.Layer({ listening: false });
    this._shelvesLayer = new window.Konva.Layer();
    this._transformer = new window.Konva.Transformer({
      rotateEnabled: false,
      keepRatio: false,
      ignoreStroke: true,
      borderStroke: colors.shelfSelectedStroke,
      anchorStroke: colors.shelfSelectedStroke,
      anchorFill: colors.gridBg,
      anchorSize: CANVAS_CONFIG.ANCHOR_SIZE_PX,
      boundBoxFunc: (oldBox, newBox) => this._boundTransformBox(oldBox, newBox),
    });

    this._shelvesLayer.add(this._transformer);
    this._stage.add(this._gridLayer);
    this._stage.add(this._shelvesLayer);

    this._bindStageEvents();
    this._bindResizeObserver();
  }

  /** Apply Light/Dark palette and redraw floor layers. */
  setTheme(themeMode) {
    this._theme = themeMode === THEME_MODES.DARK ? THEME_MODES.DARK : THEME_MODES.LIGHT;
    const colors = getThemeColors(this._theme);
    this._transformer.borderStroke(colors.shelfSelectedStroke);
    this._transformer.anchorStroke(colors.shelfSelectedStroke);
    this._transformer.anchorFill(colors.gridBg);

    this._lastGridKey = null;
    this._drawGrid();

    for (const group of this._shelfGroups.values()) {
      const labelNode = group.findOne(".shelf-label");
      const btnBg = group.findOne(".shelf-products-btn-bg");
      const btnText = group.findOne(".shelf-products-btn-text");
      if (labelNode) {
        labelNode.fill(colors.shelfText);
      }
      if (btnBg) {
        btnBg.fill(colors.shelfBtnFill);
      }
      if (btnText) {
        btnText.fill(colors.shelfBtnText);
      }
    }
    this._syncShelfStyles();
    this._shelvesLayer.batchDraw();
  }

  /** Render supermarket floor and reset zoom. */
  setStore(store) {
    this._store = store;
    this._selectedShelfNumber = null;
    this._savingShelves.clear();
    this._highlightedShelves.clear();
    this._recomputeLayout();
    this._drawGrid();
    this._drawShelves();
    this.resetZoom();
  }

  /** Redraw store shelves without resetting zoom. */
  refreshStore(store) {
    this._store = store;
    this._recomputeLayout();
    this._drawGrid();
    this._drawShelves();
  }

  /** Toggle Edit Mode vs View Mode. */
  setEditMode(isEditMode) {
    this._isEditMode = Boolean(isEditMode);
    this._syncEditCapabilities();
  }

  /** Highlight selected shelf or clear selection. */
  selectShelf(shelfNumber) {
    this._selectedShelfNumber = shelfNumber;
    this._syncEditCapabilities();
    this._syncShelfStyles();
    this._shelvesLayer.batchDraw();
  }

  /** Highlight shelves matching search results. */
  setHighlightedShelves(shelfNumbers) {
    this._highlightedShelves = new Set(shelfNumbers || []);
    this._syncShelfStyles();
    this._shelvesLayer.batchDraw();
  }

  /** Lock or unlock shelf while API save runs. */
  setShelfSaving(shelfNumber, isSaving) {
    if (isSaving) {
      this._savingShelves.add(shelfNumber);
    } else {
      this._savingShelves.delete(shelfNumber);
    }
    this._syncEditCapabilities();
    this._syncShelfStyles();
    this._shelvesLayer.batchDraw();
  }

  /** Reset pan and zoom to fit container. */
  resetZoom() {
    this._stage.scale({
      x: CANVAS_CONFIG.DEFAULT_STAGE_SCALE,
      y: CANVAS_CONFIG.DEFAULT_STAGE_SCALE,
    });
    this._stage.position({ x: 0, y: 0 });
    this._stage.batchDraw();
  }

  /** Zoom around viewport center. */
  zoomBy(factor) {
    const oldScale = this._stage.scaleX();
    const newScale = clamp(
      oldScale * factor,
      CANVAS_CONFIG.MIN_STAGE_SCALE,
      CANVAS_CONFIG.MAX_STAGE_SCALE
    );
    const center = {
      x: this._stage.width() / CANVAS_CONFIG.CENTER_DIVISOR,
      y: this._stage.height() / CANVAS_CONFIG.CENTER_DIVISOR,
    };
    this._applyZoomAtPoint(newScale, center);
  }

  /** Destroy stage and resize observer. */
  destroy() {
    if (this._resizeRafId !== null) {
      window.cancelAnimationFrame(this._resizeRafId);
      this._resizeRafId = null;
    }
    if (this._resizeObserver) {
      this._resizeObserver.disconnect();
    }
    this._stage.destroy();
  }

  _recomputeLayout() {
    const stageW = Math.max(CANVAS_CONFIG.MIN_STAGE_SIZE_PX, this._container.clientWidth);
    const stageH = Math.max(CANVAS_CONFIG.MIN_STAGE_SIZE_PX, this._container.clientHeight);
    this._stage.size({ width: stageW, height: stageH });

    if (!this._store) {
      return;
    }
    const pad = CANVAS_CONFIG.CANVAS_PADDING_PX;
    const doublePad = pad * CANVAS_CONFIG.CENTER_DIVISOR;
    const availW = Math.max(CANVAS_CONFIG.MIN_DRAW_AREA_PX, stageW - doublePad);
    const availH = Math.max(CANVAS_CONFIG.MIN_DRAW_AREA_PX, stageH - doublePad);
    this._pixelsPerMeter = Math.min(availW / this._store.width, availH / this._store.height);

    const floorW = this._store.width * this._pixelsPerMeter;
    const floorH = this._store.height * this._pixelsPerMeter;
    this._layerOffset = {
      x: (stageW - floorW) / CANVAS_CONFIG.CENTER_DIVISOR,
      y: (stageH - floorH) / CANVAS_CONFIG.CENTER_DIVISOR,
    };
    this._gridLayer.position(this._layerOffset);
    this._shelvesLayer.position(this._layerOffset);
  }

  _drawGrid() {
    if (!this._store) {
      this._lastGridKey = null;
      this._gridLayer.destroyChildren();
      this._gridLayer.batchDraw();
      return;
    }

    const ppm = this._pixelsPerMeter;
    const stepM = Math.max(
      CANVAS_CONFIG.MIN_GRID_STEP_M,
      RUNTIME_CONFIG.grid_snap_step_m || CANVAS_CONFIG.MIN_GRID_STEP_M
    );
    const gridKey = [
      this._theme,
      this._store.width,
      this._store.height,
      ppm.toFixed(CANVAS_CONFIG.PPM_PRECISION_DIGITS),
      stepM,
    ].join(":");
    if (this._lastGridKey === gridKey) {
      return;
    }
    this._lastGridKey = gridKey;
    this._gridLayer.destroyChildren();

    const colors = getThemeColors(this._theme);
    const floorW = this._store.width * ppm;
    const floorH = this._store.height * ppm;

    this._gridLayer.add(
      new window.Konva.Rect({
        x: 0,
        y: 0,
        width: floorW,
        height: floorH,
        fill: colors.gridBg,
        stroke: colors.gridBorder,
        strokeWidth: CANVAS_CONFIG.GRID_BORDER_WIDTH_PX,
      })
    );

    this._drawGridAxis({
      isVertical: true,
      limitM: this._store.width,
      spanPx: floorH,
      stepM,
      ppm,
      colors,
    });
    this._drawGridAxis({
      isVertical: false,
      limitM: this._store.height,
      spanPx: floorW,
      stepM,
      ppm,
      colors,
    });
    this._gridLayer.batchDraw();
  }

  _drawGridAxis({ isVertical, limitM, spanPx, stepM, ppm, colors }) {
    for (let posM = stepM; posM < limitM; posM = snapToGrid(posM + stepM, stepM)) {
      const isMajor = Math.abs(posM - Math.round(posM)) < FLOAT_TOLERANCE;
      const posPx = posM * ppm;
      this._gridLayer.add(
        new window.Konva.Line({
          points: isVertical ? [posPx, 0, posPx, spanPx] : [0, posPx, spanPx, posPx],
          stroke: isMajor ? colors.gridMajor : colors.gridMinor,
          strokeWidth: isMajor
            ? CANVAS_CONFIG.GRID_MAJOR_STROKE_WIDTH_PX
            : CANVAS_CONFIG.GRID_MINOR_STROKE_WIDTH_PX,
        })
      );
      if (isMajor && ppm >= CANVAS_CONFIG.GRID_LABEL_MIN_PPM) {
        this._gridLayer.add(
          new window.Konva.Text({
            x: isVertical
              ? posPx + CANVAS_CONFIG.GRID_LABEL_AXIS_OFFSET_PX
              : CANVAS_CONFIG.GRID_LABEL_EDGE_OFFSET_PX,
            y: isVertical
              ? CANVAS_CONFIG.GRID_LABEL_EDGE_OFFSET_PX
              : posPx + CANVAS_CONFIG.GRID_LABEL_AXIS_OFFSET_PX,
            text: `${Math.round(posM)}${RUNTIME_CONFIG.coordinate_unit}`,
            fontSize: CANVAS_CONFIG.GRID_LABEL_FONT_SIZE_PX,
            fill: colors.gridLabel,
          })
        );
      }
    }
  }

  _drawShelves() {
    for (const group of this._shelfGroups.values()) {
      group.destroy();
    }
    this._shelfGroups.clear();
    this._transformer.nodes([]);

    if (!this._store) {
      this._shelvesLayer.batchDraw();
      return;
    }

    for (const shelf of this._store.shelves || []) {
      const group = this._createShelfGroup(shelf);
      this._shelfGroups.set(shelf.shelf_number, group);
      this._shelvesLayer.add(group);
    }

    this._transformer.moveToTop();
    this._syncEditCapabilities();
    this._syncShelfStyles();
    this._shelvesLayer.batchDraw();
  }

  _createShelfGroup(shelf) {
    const ppm = this._pixelsPerMeter;
    const widthPx = shelf.width * ppm;
    const heightPx = shelf.height * ppm;
    const colors = getThemeColors(this._theme);

    const group = new window.Konva.Group({
      x: shelf.x * ppm,
      y: shelf.y * ppm,
      draggable: false,
      dragBoundFunc: (pos) => this._boundShelfDrag(group, shelf, pos),
    });

    const rect = new window.Konva.Rect({
      name: "shelf-rect",
      x: 0,
      y: 0,
      width: widthPx,
      height: heightPx,
      fill: colors.shelfFill,
      stroke: colors.shelfStroke,
      strokeWidth: CANVAS_CONFIG.SHELF_STROKE_WIDTH_PX,
      cornerRadius: CANVAS_CONFIG.SHELF_CORNER_RADIUS_PX,
    });

    const pad = CANVAS_CONFIG.SHELF_LABEL_PADDING_PX;
    const labelText = new window.Konva.Text({
      name: "shelf-label",
      x: pad,
      y: pad,
      width: Math.max(
        CANVAS_CONFIG.SHELF_LABEL_MIN_SIZE_PX,
        widthPx - pad * CANVAS_CONFIG.CENTER_DIVISOR
      ),
      height: Math.max(
        CANVAS_CONFIG.SHELF_LABEL_MIN_SIZE_PX,
        heightPx - CANVAS_CONFIG.SHELF_LABEL_BOTTOM_RESERVE_PX
      ),
      text: `#${shelf.shelf_number} ${shelf.label}`,
      fontSize: CANVAS_CONFIG.SHELF_LABEL_FONT_SIZE_PX,
      fontStyle: "600",
      fill: colors.shelfText,
      wrap: "word",
      ellipsis: true,
      listening: false,
    });

    const productsBtn = this._createShelfProductsButton(shelf, widthPx, heightPx, colors);

    group.add(rect);
    group.add(labelText);
    group.add(productsBtn);

    group.setAttr("shelfNumber", shelf.shelf_number);
    group.setAttr("expiryStatus", getShelfExpiryStatus(shelf));
    group.setAttr("shelfRect", {
      x: shelf.x,
      y: shelf.y,
      width: shelf.width,
      height: shelf.height,
    });

    group.on("click tap", (evt) => {
      evt.cancelBubble = true;
      this._onSelectShelf(shelf.shelf_number);
    });

    group.on("dragstart", () => {
      this._onSelectShelf(shelf.shelf_number);
    });

    group.on("dragend", () => {
      if (this._suppressNextDragEnd) {
        this._suppressNextDragEnd = false;
        this._restoreShelfGroupGeometry(group, group.getAttr("shelfRect"));
        return;
      }
      this._handleShelfGeometryCommit(group, shelf.shelf_number);
    });

    group.on("transformend", () => {
      if (this._suppressNextTransformEnd) {
        this._suppressNextTransformEnd = false;
        this._restoreShelfGroupGeometry(group, group.getAttr("shelfRect"));
        return;
      }
      this._handleShelfGeometryCommit(group, shelf.shelf_number);
    });

    return group;
  }

  _createShelfProductsButton(shelf, widthPx, heightPx, colors) {
    const itemCount = (shelf.products || []).length;
    const offset = CANVAS_CONFIG.SHELF_BTN_OFFSET_PX;
    const btnW = Math.min(
      Math.max(CANVAS_CONFIG.BUTTON_MIN_W_PX, widthPx - offset * CANVAS_CONFIG.CENTER_DIVISOR),
      CANVAS_CONFIG.SHELF_BTN_MAX_W_PX
    );
    const btnH = CANVAS_CONFIG.BUTTON_H_PX;
    const btnX = Math.max(CANVAS_CONFIG.SHELF_BTN_MIN_EDGE_PX, widthPx - btnW - offset);
    const btnY = Math.max(CANVAS_CONFIG.SHELF_BTN_MIN_EDGE_PX, heightPx - btnH - offset);

    const btnGroup = new window.Konva.Group({
      name: "shelf-products-btn",
      x: btnX,
      y: btnY,
    });

    const btnBg = new window.Konva.Rect({
      name: "shelf-products-btn-bg",
      x: 0,
      y: 0,
      width: btnW,
      height: btnH,
      fill: colors.shelfBtnFill,
      cornerRadius: CANVAS_CONFIG.SHELF_BTN_CORNER_RADIUS_PX,
      // Keep touch hit target >= 44x44 screen pixels across zoom levels.
      hitFunc: (context, shape) => {
        const stageScale = Math.max(CANVAS_CONFIG.MIN_ZOOM_SCALE_GUARD, this._stage.scaleX());
        const minLocal = CANVAS_CONFIG.TOUCH_TARGET_PX / stageScale;
        const hitW = Math.max(shape.width(), minLocal);
        const hitH = Math.max(shape.height(), minLocal);
        const offsetX = (shape.width() - hitW) / CANVAS_CONFIG.CENTER_DIVISOR;
        const offsetY = (shape.height() - hitH) / CANVAS_CONFIG.CENTER_DIVISOR;
        context.beginPath();
        context.rect(offsetX, offsetY, hitW, hitH);
        context.closePath();
        context.fillStrokeShape(shape);
      },
    });

    const btnText = new window.Konva.Text({
      name: "shelf-products-btn-text",
      x: 0,
      y: 0,
      width: btnW,
      height: btnH,
      text: `Items: ${itemCount}`,
      fontSize: CANVAS_CONFIG.SHELF_BTN_FONT_SIZE_PX,
      fontStyle: "700",
      fill: colors.shelfBtnText,
      align: "center",
      verticalAlign: "middle",
      listening: false,
    });

    btnGroup.add(btnBg);
    btnGroup.add(btnText);

    btnGroup.on("mousedown touchstart", (evt) => {
      evt.cancelBubble = true;
    });
    btnGroup.on("click tap", (evt) => {
      evt.cancelBubble = true;
      this._onOpenShelfProducts(shelf.shelf_number);
    });
    btnGroup.on("mouseenter", () => {
      this._container.style.cursor = "pointer";
    });
    btnGroup.on("mouseleave", () => {
      this._container.style.cursor = "";
    });

    return btnGroup;
  }

  _positionProductsButton(group, widthPx, heightPx) {
    const btnGroup = group.findOne(".shelf-products-btn");
    const btnBg = group.findOne(".shelf-products-btn-bg");
    const btnText = group.findOne(".shelf-products-btn-text");
    if (!btnGroup || !btnBg || !btnText) {
      return;
    }
    const offset = CANVAS_CONFIG.SHELF_BTN_OFFSET_PX;
    const btnW = Math.min(
      Math.max(CANVAS_CONFIG.BUTTON_MIN_W_PX, widthPx - offset * CANVAS_CONFIG.CENTER_DIVISOR),
      CANVAS_CONFIG.SHELF_BTN_MAX_W_PX
    );
    const btnH = CANVAS_CONFIG.BUTTON_H_PX;
    btnGroup.position({
      x: Math.max(CANVAS_CONFIG.SHELF_BTN_MIN_EDGE_PX, widthPx - btnW - offset),
      y: Math.max(CANVAS_CONFIG.SHELF_BTN_MIN_EDGE_PX, heightPx - btnH - offset),
    });
    btnBg.size({ width: btnW, height: btnH });
    btnText.size({ width: btnW, height: btnH });
  }

  _handleShelfGeometryCommit(group, shelfNumber) {
    if (!this._store) {
      return;
    }
    const rectNode = group.findOne(".shelf-rect");
    const labelNode = group.findOne(".shelf-label");
    if (!rectNode || !labelNode) {
      return;
    }

    const ppm = this._pixelsPerMeter;
    const step = RUNTIME_CONFIG.grid_snap_step_m || CANVAS_CONFIG.MIN_GRID_STEP_M;
    const limits = RUNTIME_CONFIG.shelf_limits;
    const prevRect = group.getAttr("shelfRect");

    const rawW = (rectNode.width() * group.scaleX()) / ppm;
    const rawH = (rectNode.height() * group.scaleY()) / ppm;
    const nextW = clamp(snapToGrid(rawW, step), limits.min_width_m, limits.max_width_m);
    const nextH = clamp(snapToGrid(rawH, step), limits.min_height_m, limits.max_height_m);

    const rawX = group.x() / ppm;
    const rawY = group.y() / ppm;
    const nextX = clamp(snapToGrid(rawX, step), 0, Math.max(0, this._store.width - nextW));
    const nextY = clamp(snapToGrid(rawY, step), 0, Math.max(0, this._store.height - nextH));

    group.scale({
      x: CANVAS_CONFIG.DEFAULT_STAGE_SCALE,
      y: CANVAS_CONFIG.DEFAULT_STAGE_SCALE,
    });
    const nextRect = { x: nextX, y: nextY, width: nextW, height: nextH };
    this._restoreShelfGroupGeometry(group, nextRect);

    const unchanged =
      Math.abs(nextRect.x - prevRect.x) < FLOAT_TOLERANCE &&
      Math.abs(nextRect.y - prevRect.y) < FLOAT_TOLERANCE &&
      Math.abs(nextRect.width - prevRect.width) < FLOAT_TOLERANCE &&
      Math.abs(nextRect.height - prevRect.height) < FLOAT_TOLERANCE;
    if (unchanged) {
      return;
    }

    this._onCommitShelfRect(shelfNumber, nextRect, prevRect);
  }

  _restoreShelfGroupGeometry(group, rect) {
    const ppm = this._pixelsPerMeter;
    const widthPx = rect.width * ppm;
    const heightPx = rect.height * ppm;
    group.position({ x: rect.x * ppm, y: rect.y * ppm });
    group.scale({
      x: CANVAS_CONFIG.DEFAULT_STAGE_SCALE,
      y: CANVAS_CONFIG.DEFAULT_STAGE_SCALE,
    });

    const rectNode = group.findOne(".shelf-rect");
    const labelNode = group.findOne(".shelf-label");
    if (rectNode) {
      rectNode.size({ width: widthPx, height: heightPx });
    }
    if (labelNode) {
      const pad = CANVAS_CONFIG.SHELF_LABEL_PADDING_PX;
      labelNode.size({
        width: Math.max(
          CANVAS_CONFIG.SHELF_LABEL_MIN_SIZE_PX,
          widthPx - pad * CANVAS_CONFIG.CENTER_DIVISOR
        ),
        height: Math.max(
          CANVAS_CONFIG.SHELF_LABEL_MIN_SIZE_PX,
          heightPx - CANVAS_CONFIG.SHELF_LABEL_BOTTOM_RESERVE_PX
        ),
      });
    }
    this._positionProductsButton(group, widthPx, heightPx);
    this._transformer.forceUpdate();
    this._shelvesLayer.batchDraw();
  }

  _boundShelfDrag(group, shelf, absPos) {
    if (!this._store) {
      return absPos;
    }
    const parent = group.getParent();
    if (!parent) {
      return absPos;
    }
    const parentTransform = parent.getAbsoluteTransform();
    const local = parentTransform.copy().invert().point(absPos);
    const ppm = this._pixelsPerMeter;
    const step = RUNTIME_CONFIG.grid_snap_step_m || CANVAS_CONFIG.MIN_GRID_STEP_M;
    const currentRect = group.getAttr("shelfRect") || shelf;

    const snappedX = snapToGrid(local.x / ppm, step);
    const snappedY = snapToGrid(local.y / ppm, step);
    const clampedX = clamp(snappedX, 0, Math.max(0, this._store.width - currentRect.width));
    const clampedY = clamp(snappedY, 0, Math.max(0, this._store.height - currentRect.height));

    return parentTransform.point({ x: clampedX * ppm, y: clampedY * ppm });
  }

  _boundTransformBox(oldBox, newBox) {
    if (!this._store) {
      return oldBox;
    }
    const layerTransform = this._shelvesLayer.getAbsoluteTransform();
    const inv = layerTransform.copy().invert();
    const topLeft = inv.point({ x: newBox.x, y: newBox.y });
    const bottomRight = inv.point({
      x: newBox.x + newBox.width,
      y: newBox.y + newBox.height,
    });

    const ppm = this._pixelsPerMeter;
    const x1 = topLeft.x / ppm;
    const y1 = topLeft.y / ppm;
    const x2 = bottomRight.x / ppm;
    const y2 = bottomRight.y / ppm;
    const widthM = x2 - x1;
    const heightM = y2 - y1;

    const limits = RUNTIME_CONFIG.shelf_limits;
    const eps = CANVAS_CONFIG.GEOMETRY_EPSILON;
    const outOfBounds =
      x1 < -eps ||
      y1 < -eps ||
      x2 > this._store.width + eps ||
      y2 > this._store.height + eps;
    const invalidSize =
      widthM < limits.min_width_m - eps ||
      widthM > limits.max_width_m + eps ||
      heightM < limits.min_height_m - eps ||
      heightM > limits.max_height_m + eps;

    return outOfBounds || invalidSize ? oldBox : newBox;
  }

  _syncEditCapabilities() {
    let attachedGroup = null;
    for (const [shelfNumber, group] of this._shelfGroups.entries()) {
      const isSaving = this._savingShelves.has(shelfNumber);
      const canDrag = this._isEditMode && !isSaving && !this._isPinching;
      group.draggable(canDrag);
      if (shelfNumber === this._selectedShelfNumber && canDrag) {
        attachedGroup = group;
      }
    }
    this._transformer.nodes(attachedGroup ? [attachedGroup] : []);
  }

  _syncShelfStyles() {
    const colors = getThemeColors(this._theme);
    for (const [shelfNumber, group] of this._shelfGroups.entries()) {
      const rectNode = group.findOne(".shelf-rect");
      if (!rectNode) {
        continue;
      }
      const isSaving = this._savingShelves.has(shelfNumber);
      const isSelected = shelfNumber === this._selectedShelfNumber;
      const isHighlighted = this._highlightedShelves.has(shelfNumber);
      const expiryStatus = group.getAttr("expiryStatus") || EXPIRY_STATUS.OK;

      let fillColor = colors.shelfFill;
      let strokeColor = colors.shelfStroke;
      if (isSaving) {
        fillColor = colors.shelfSavingFill;
      } else if (expiryStatus === EXPIRY_STATUS.EXPIRED) {
        fillColor = colors.shelfExpiredFill;
        strokeColor = colors.shelfExpiredStroke;
      } else if (expiryStatus === EXPIRY_STATUS.SOON) {
        fillColor = colors.shelfWarningFill;
        strokeColor = colors.shelfWarningStroke;
      } else if (isSelected) {
        fillColor = colors.shelfSelectedFill;
      }

      if (isHighlighted) {
        strokeColor = colors.shelfMatchStroke;
      } else if (isSelected && expiryStatus === EXPIRY_STATUS.OK) {
        strokeColor = colors.shelfSelectedStroke;
      }

      rectNode.fill(fillColor);
      rectNode.stroke(strokeColor);
      rectNode.strokeWidth(
        isHighlighted
          ? CANVAS_CONFIG.SHELF_HIGHLIGHT_STROKE_WIDTH_PX
          : isSelected
            ? CANVAS_CONFIG.SHELF_SELECTED_STROKE_WIDTH_PX
            : CANVAS_CONFIG.SHELF_STROKE_WIDTH_PX
      );
      rectNode.shadowColor(colors.shelfMatchStroke);
      rectNode.shadowBlur(isHighlighted ? CANVAS_CONFIG.SHELF_HIGHLIGHT_SHADOW_BLUR_PX : 0);
      rectNode.shadowOpacity(isHighlighted ? CANVAS_CONFIG.SHELF_HIGHLIGHT_SHADOW_OPACITY : 0);
    }
  }

  _applyZoomAtPoint(newScale, pointerPos) {
    const oldScale = this._stage.scaleX();
    const mousePointTo = {
      x: (pointerPos.x - this._stage.x()) / oldScale,
      y: (pointerPos.y - this._stage.y()) / oldScale,
    };
    this._stage.scale({ x: newScale, y: newScale });
    this._stage.position({
      x: pointerPos.x - mousePointTo.x * newScale,
      y: pointerPos.y - mousePointTo.y * newScale,
    });
    this._stage.batchDraw();
  }

  _bindStageEvents() {
    this._stage.on("click tap", (evt) => {
      if (evt.target === this._stage) {
        this._onSelectShelf(null);
      }
    });

    this._stage.on("wheel", (evt) => {
      evt.evt.preventDefault();
      const pointer = this._stage.getPointerPosition();
      if (!pointer) {
        return;
      }
      const oldScale = this._stage.scaleX();
      const direction = evt.evt.deltaY > 0 ? -1 : 1;
      const factor =
        direction > 0 ? CANVAS_CONFIG.ZOOM_STEP_FACTOR : 1 / CANVAS_CONFIG.ZOOM_STEP_FACTOR;
      const newScale = clamp(
        oldScale * factor,
        CANVAS_CONFIG.MIN_STAGE_SCALE,
        CANVAS_CONFIG.MAX_STAGE_SCALE
      );
      this._applyZoomAtPoint(newScale, pointer);
    });

    const contentEl = this._stage.content;
    contentEl.addEventListener(
      "touchstart",
      (evt) => {
        if (evt.touches.length < CANVAS_CONFIG.MIN_PINCH_TOUCHES) {
          return;
        }
        evt.preventDefault();
        this._enterPinchMode(evt.touches[0], evt.touches[1]);
      },
      { passive: false }
    );

    contentEl.addEventListener(
      "touchmove",
      (evt) => {
        if (!this._isPinching || evt.touches.length < CANVAS_CONFIG.MIN_PINCH_TOUCHES) {
          return;
        }
        evt.preventDefault();
        this._handlePinchMove(evt.touches[0], evt.touches[1]);
      },
      { passive: false }
    );

    const endPinch = (evt) => {
      if (this._isPinching && evt.touches.length < CANVAS_CONFIG.MIN_PINCH_TOUCHES) {
        this._isPinching = false;
        this._lastPinchCenter = null;
        this._lastPinchDist = 0;
        this._stage.draggable(true);
        this._syncEditCapabilities();
      }
    };
    contentEl.addEventListener("touchend", endPinch);
    contentEl.addEventListener("touchcancel", endPinch);
  }

  _enterPinchMode(touchA, touchB) {
    this._isPinching = true;
    this._stage.draggable(false);
    if (this._stage.isDragging()) {
      this._stage.stopDrag();
    }
    // Cancel active shelf drag/transform without triggering an API update.
    if (this._transformer.isTransforming()) {
      this._suppressNextTransformEnd = true;
      this._transformer.stopTransform();
    }
    for (const group of this._shelfGroups.values()) {
      if (group.isDragging()) {
        this._suppressNextDragEnd = true;
        group.stopDrag();
      }
    }
    this._syncEditCapabilities();
    const bounds = this._container.getBoundingClientRect();
    this._lastPinchDist = getTouchDistance(touchA, touchB);
    this._lastPinchCenter = getTouchCenter(touchA, touchB, bounds);
  }

  _handlePinchMove(touchA, touchB) {
    const bounds = this._container.getBoundingClientRect();
    const center = getTouchCenter(touchA, touchB, bounds);
    const dist = getTouchDistance(touchA, touchB);
    if (!this._lastPinchCenter || this._lastPinchDist <= 0) {
      this._lastPinchDist = dist;
      this._lastPinchCenter = center;
      return;
    }

    const oldScale = this._stage.scaleX();
    const newScale = clamp(
      oldScale * (dist / this._lastPinchDist),
      CANVAS_CONFIG.MIN_STAGE_SCALE,
      CANVAS_CONFIG.MAX_STAGE_SCALE
    );
    const pointTo = {
      x: (this._lastPinchCenter.x - this._stage.x()) / oldScale,
      y: (this._lastPinchCenter.y - this._stage.y()) / oldScale,
    };
    this._stage.scale({ x: newScale, y: newScale });
    this._stage.position({
      x: center.x - pointTo.x * newScale,
      y: center.y - pointTo.y * newScale,
    });
    this._stage.batchDraw();

    this._lastPinchDist = dist;
    this._lastPinchCenter = center;
  }

  _bindResizeObserver() {
    if (typeof window.ResizeObserver === "undefined") {
      return;
    }
    this._resizeObserver = new window.ResizeObserver(() => {
      if (
        this._container.clientWidth < CANVAS_CONFIG.MIN_RESIZE_DIM_PX ||
        this._container.clientHeight < CANVAS_CONFIG.MIN_RESIZE_DIM_PX
      ) {
        return;
      }
      if (this._resizeRafId !== null) {
        return;
      }
      this._resizeRafId = window.requestAnimationFrame(() => {
        this._resizeRafId = null;
        this._recomputeLayout();
        this._drawGrid();
        this._drawShelves();
      });
    });
    this._resizeObserver.observe(this._container);
  }
}