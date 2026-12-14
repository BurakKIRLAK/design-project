/** Konva.js 2D store floor renderer and touch/mouse controller. */

import {
  CANVAS_CONFIG,
  EXPIRY_STATUS,
  FLOAT_TOLERANCE,
  ROTATION_CONFIG,
  RUNTIME_CONFIG,
  SHELF_COLORS,
  SHELF_ICON_SYMBOLS,
  SHELF_SHAPES,
  THEME_MODES,
  getShelfStyleColors,
  getThemeColors,
} from "./constants.js";
import { createFixtureGroup, syncFixtureGroupStyle } from "./fixtures.js";
import {
  clamp,
  getProductExpiryInfo,
  getShelfExpiryStatus,
  isSolidFixture,
  rectsOverlap,
  snapToGrid,
  validateShelfInStore,
} from "./helpers.js";
import { computeAisleDimensions } from "./layout.js";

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
    this._onSelectShelves = callbacks.onSelectShelves || (() => {});
    this._onSelectFixture = callbacks.onSelectFixture || (() => {});
    this._onOpenShelfProducts = callbacks.onOpenShelfProducts || (() => {});
    this._onCommitShelfRect = callbacks.onCommitShelfRect || (() => {});
    this._onCommitFixtureRect = callbacks.onCommitFixtureRect || (() => {});
    this._onDragPreview = callbacks.onDragPreview || (() => {});

    window.Konva.pixelRatio = Math.min(
      window.devicePixelRatio || CANVAS_CONFIG.DEFAULT_STAGE_SCALE,
      CANVAS_CONFIG.MAX_DEVICE_PIXEL_RATIO
    );
    window.Konva.dragDistance = CANVAS_CONFIG.DRAG_DISTANCE_PX;

    this._store = null;
    this._isEditMode = false;
    this._snapToGrid = true;
    this._isMultiSelectMode = false;
    this._showDimensions = false;
    this._selectedShelfNumber = null;
    this._selectedShelfNumbers = new Set();
    this._selectedFixtureId = null;
    this._savingShelves = new Set();
    this._savingFixtures = new Set();
    this._highlightedShelves = new Set();
    this._liveInvalidShelf = null;
    this._shelfGroups = new Map();
    this._shelfNodes = new Map();
    this._fixtureGroups = new Map();
    this._boxSelectStart = null;
    this._pixelsPerMeter = CANVAS_CONFIG.DEFAULT_PIXELS_PER_METER;
    this._layerOffset = { x: 0, y: 0 };
    this._lastGridKey = null;
    this._lastGuideKey = "";
    this._lastPreviewKey = null;
    this._dotsVisible = null;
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

    // Layer stack keeps storage_zone below shelves, solid fixtures above, and dims non-interactive.
    this._gridLayer = new window.Konva.Layer({ listening: false });
    this._storageLayer = new window.Konva.Layer();
    this._guideLayer = new window.Konva.Layer({ listening: false });
    this._shelvesLayer = new window.Konva.Layer();
    this._fixturesLayer = new window.Konva.Layer();
    this._dimensionsLayer = new window.Konva.Layer({ listening: false });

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
    this._fixtureTransformer = new window.Konva.Transformer({
      rotateEnabled: false,
      keepRatio: false,
      ignoreStroke: true,
      borderStroke: colors.fixtureSelectedStroke,
      anchorStroke: colors.fixtureSelectedStroke,
      anchorFill: colors.gridBg,
      anchorSize: CANVAS_CONFIG.ANCHOR_SIZE_PX,
      boundBoxFunc: (oldBox, newBox) => this._boundTransformBox(oldBox, newBox, true),
    });
    this._storageTransformer = new window.Konva.Transformer({
      rotateEnabled: false,
      keepRatio: false,
      ignoreStroke: true,
      borderStroke: colors.fixtureSelectedStroke,
      anchorStroke: colors.fixtureSelectedStroke,
      anchorFill: colors.gridBg,
      anchorSize: CANVAS_CONFIG.ANCHOR_SIZE_PX,
      boundBoxFunc: (oldBox, newBox) => this._boundTransformBox(oldBox, newBox, true),
    });
    this._selectionBoxNode = new window.Konva.Rect({
      visible: false,
      fill: colors.selectionBoxFill,
      stroke: colors.selectionBoxStroke,
      strokeWidth: 1.5,
      dash: CANVAS_CONFIG.SELECTION_BOX_DASH,
      listening: false,
    });

    this._storageLayer.add(this._storageTransformer);
    this._shelvesLayer.add(this._transformer);
    this._shelvesLayer.add(this._selectionBoxNode);
    this._fixturesLayer.add(this._fixtureTransformer);

    this._stage.add(this._gridLayer);
    this._stage.add(this._storageLayer);
    this._stage.add(this._guideLayer);
    this._stage.add(this._shelvesLayer);
    this._stage.add(this._fixturesLayer);
    this._stage.add(this._dimensionsLayer);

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
    this._fixtureTransformer.borderStroke(colors.fixtureSelectedStroke);
    this._fixtureTransformer.anchorStroke(colors.fixtureSelectedStroke);
    this._fixtureTransformer.anchorFill(colors.gridBg);
    this._storageTransformer.borderStroke(colors.fixtureSelectedStroke);
    this._storageTransformer.anchorStroke(colors.fixtureSelectedStroke);
    this._storageTransformer.anchorFill(colors.gridBg);
    this._selectionBoxNode.fill(colors.selectionBoxFill);
    this._selectionBoxNode.stroke(colors.selectionBoxStroke);

    this._lastGridKey = null;
    this._drawGrid();
    this._drawFixtures();
    this._drawShelves();
    this._drawDimensions();
  }

  /** Toggle grid snapping precision. */
  setSnapToGrid(enabled) {
    this._snapToGrid = Boolean(enabled);
  }

  /** Toggle touch-friendly multi-select mode. */
  setMultiSelectMode(enabled) {
    this._isMultiSelectMode = Boolean(enabled);
  }

  /** Toggle vector aisle dimension lines overlay. */
  setShowDimensions(enabled) {
    this._showDimensions = Boolean(enabled);
    this._drawDimensions();
  }

  /** Return current dimension lines toggle state. */
  getShowDimensions() {
    return this._showDimensions;
  }

  /** Render supermarket floor and reset zoom. */
  setStore(store) {
    this._store = store;
    this._selectedShelfNumber = null;
    this._selectedShelfNumbers.clear();
    this._selectedFixtureId = null;
    this._savingShelves.clear();
    this._savingFixtures.clear();
    this._highlightedShelves.clear();
    this._clearGuides();
    this._recomputeLayout();
    this._drawGrid();
    this._drawFixtures();
    this._drawShelves();
    this._drawDimensions();
    this.resetZoom();
  }

  /** Redraw store shelves and fixtures without resetting zoom. */
  refreshStore(store) {
    this._store = store;
    this._clearGuides();
    this._recomputeLayout();
    this._drawGrid();
    this._drawFixtures();
    this._drawShelves();
    this._drawDimensions();
  }

  /** Toggle Edit Mode vs View Mode. */
  setEditMode(isEditMode) {
    this._isEditMode = Boolean(isEditMode);
    this._syncEditCapabilities();
  }

  /** Highlight single selected shelf or clear selection. */
  selectShelf(shelfNumber) {
    this._selectedFixtureId = null;
    this._selectedShelfNumbers.clear();
    if (shelfNumber !== null && shelfNumber !== undefined) {
      this._selectedShelfNumbers.add(shelfNumber);
      this._selectedShelfNumber = shelfNumber;
    } else {
      this._selectedShelfNumber = null;
    }
    this._syncEditCapabilities();
    this._syncShelfStyles();
    this._syncFixtureStyles();
    this._drawDimensions();
    this._shelvesLayer.batchDraw();
    this._fixturesLayer.batchDraw();
    this._storageLayer.batchDraw();
  }

  /** Highlight multiple selected shelves. */
  selectShelves(shelfNumbers) {
    this._selectedFixtureId = null;
    const cleaned = (shelfNumbers || []).filter((n) => n !== null && n !== undefined);
    this._selectedShelfNumbers = new Set(cleaned);
    this._selectedShelfNumber = cleaned.length > 0 ? cleaned[cleaned.length - 1] : null;
    this._syncEditCapabilities();
    this._syncShelfStyles();
    this._syncFixtureStyles();
    this._drawDimensions();
    this._shelvesLayer.batchDraw();
    this._fixturesLayer.batchDraw();
    this._storageLayer.batchDraw();
  }

  /** Highlight selected architectural fixture. */
  selectFixture(fixtureId) {
    this._selectedShelfNumber = null;
    this._selectedShelfNumbers.clear();
    this._selectedFixtureId = fixtureId || null;
    this._syncEditCapabilities();
    this._syncShelfStyles();
    this._syncFixtureStyles();
    this._drawDimensions();
    this._shelvesLayer.batchDraw();
    this._fixturesLayer.batchDraw();
    this._storageLayer.batchDraw();
  }

  /** Lock or unlock fixture while API save runs. */
  setFixtureSaving(fixtureId, isSaving) {
    if (isSaving) {
      this._savingFixtures.add(fixtureId);
    } else {
      this._savingFixtures.delete(fixtureId);
    }
    this._syncEditCapabilities();
    this._syncFixtureStyles();
    this._fixturesLayer.batchDraw();
    this._storageLayer.batchDraw();
  }

  /** Export clean floor canvas data URL hiding edit handles. */
  async exportFloorDataUrl({ includeDimensions = false } = {}) {
    const prevScale = { ...this._stage.scale() };
    const prevPos = { ...this._stage.position() };
    const prevDims = this._showDimensions;
    const prevSelectedShelf = this._selectedShelfNumber;
    const prevSelectedShelves = Array.from(this._selectedShelfNumbers);
    const prevSelectedFixture = this._selectedFixtureId;
    const prevHighlights = Array.from(this._highlightedShelves);

    try {
      this._transformer.nodes([]);
      this._fixtureTransformer.nodes([]);
      this._storageTransformer.nodes([]);
      this._selectionBoxNode.visible(false);
      this._guideLayer.visible(false);
      this._highlightedShelves.clear();
      this._selectedShelfNumber = null;
      this._selectedShelfNumbers.clear();
      this._selectedFixtureId = null;
      this._syncShelfStyles();
      this._syncFixtureStyles();
      this._showDimensions = Boolean(includeDimensions);
      this._drawDimensions();
      this.resetZoom();
      this._stage.draw();

      const floorW = (this._store?.width || 10) * this._pixelsPerMeter + CANVAS_CONFIG.CANVAS_PADDING_PX * 2;
      const floorH = (this._store?.height || 10) * this._pixelsPerMeter + CANVAS_CONFIG.CANVAS_PADDING_PX * 2;
      const x = Math.max(0, this._layerOffset.x - CANVAS_CONFIG.CANVAS_PADDING_PX);
      const y = Math.max(0, this._layerOffset.y - CANVAS_CONFIG.CANVAS_PADDING_PX);
      return this._stage.toDataURL({
        x,
        y,
        width: Math.min(this._stage.width() - x, floorW),
        height: Math.min(this._stage.height() - y, floorH),
        pixelRatio: CANVAS_CONFIG.EXPORT_PIXEL_RATIO,
      });
    } finally {
      this._guideLayer.visible(true);
      this._showDimensions = prevDims;
      this._highlightedShelves = new Set(prevHighlights);
      this._selectedShelfNumber = prevSelectedShelf;
      this._selectedShelfNumbers = new Set(prevSelectedShelves);
      this._selectedFixtureId = prevSelectedFixture;
      this._stage.scale(prevScale);
      this._stage.position(prevPos);
      this._syncProductDotsLod();
      this._syncEditCapabilities();
      this._syncShelfStyles();
      this._syncFixtureStyles();
      this._drawDimensions();
      this._stage.batchDraw();
    }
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
    this._syncProductDotsLod();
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

  _getSnapStep() {
    if (!this._snapToGrid) {
      return CANVAS_CONFIG.FINE_SNAP_STEP_M;
    }
    return Math.max(
      CANVAS_CONFIG.MIN_GRID_STEP_M,
      RUNTIME_CONFIG.grid_snap_step_m || CANVAS_CONFIG.MIN_GRID_STEP_M
    );
  }

  _shouldShowProductDots() {
    return this._stage.scaleX() >= CANVAS_CONFIG.LOD_PRODUCT_DOTS_SCALE;
  }

  _syncProductDotsLod() {
    const visible = this._shouldShowProductDots();
    if (this._dotsVisible === visible) {
      return;
    }
    this._dotsVisible = visible;
    for (const refs of this._shelfNodes.values()) {
      if (refs.dotsGroup) {
        refs.dotsGroup.visible(visible);
      }
    }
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
    this._storageLayer.position(this._layerOffset);
    this._guideLayer.position(this._layerOffset);
    this._shelvesLayer.position(this._layerOffset);
    this._fixturesLayer.position(this._layerOffset);
    this._dimensionsLayer.position(this._layerOffset);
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
    this._drawRulerTicks(ppm, colors);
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
    }
  }

  _drawRulerTicks(ppm, colors) {
    const labelStep =
      ppm >= CANVAS_CONFIG.RULER_STEP_DENSE_PPM
        ? 1
        : ppm >= CANVAS_CONFIG.RULER_STEP_MEDIUM_PPM
          ? CANVAS_CONFIG.RULER_STEP_MEDIUM_M
          : CANVAS_CONFIG.RULER_STEP_COARSE_M;
    const tickLen = CANVAS_CONFIG.RULER_TICK_LEN_PX;
    const unit = RUNTIME_CONFIG.coordinate_unit;

    for (let xM = 0; xM <= Math.floor(this._store.width); xM += 1) {
      const xPx = xM * ppm;
      this._gridLayer.add(
        new window.Konva.Line({
          points: [xPx, 0, xPx, -tickLen],
          stroke: colors.rulerTick,
          strokeWidth: CANVAS_CONFIG.GRID_MAJOR_STROKE_WIDTH_PX,
        })
      );
      if (xM % labelStep === 0) {
        this._gridLayer.add(
          new window.Konva.Text({
            x: xPx - CANVAS_CONFIG.RULER_LEFT_LABEL_W_PX / CANVAS_CONFIG.CENTER_DIVISOR,
            y: CANVAS_CONFIG.RULER_TOP_LABEL_Y_PX,
            width: CANVAS_CONFIG.RULER_LEFT_LABEL_W_PX,
            align: "center",
            text: `${xM}${unit}`,
            fontSize: CANVAS_CONFIG.RULER_FONT_SIZE_PX,
            fill: colors.rulerText,
          })
        );
      }
    }

    for (let yM = 0; yM <= Math.floor(this._store.height); yM += 1) {
      const yPx = yM * ppm;
      this._gridLayer.add(
        new window.Konva.Line({
          points: [0, yPx, -tickLen, yPx],
          stroke: colors.rulerTick,
          strokeWidth: CANVAS_CONFIG.GRID_MAJOR_STROKE_WIDTH_PX,
        })
      );
      if (yM > 0 && yM % labelStep === 0) {
        this._gridLayer.add(
          new window.Konva.Text({
            x: CANVAS_CONFIG.RULER_LEFT_LABEL_X_PX,
            y: yPx - CANVAS_CONFIG.RULER_FONT_SIZE_PX / CANVAS_CONFIG.CENTER_DIVISOR,
            width: CANVAS_CONFIG.RULER_LEFT_LABEL_W_PX,
            align: "right",
            text: `${yM}`,
            fontSize: CANVAS_CONFIG.RULER_FONT_SIZE_PX,
            fill: colors.rulerText,
          })
        );
      }
    }
  }

  _clearGuides() {
    const hadInvalid = this._liveInvalidShelf !== null;
    this._liveInvalidShelf = null;
    this._lastPreviewKey = null;
    if (this._lastGuideKey !== "") {
      this._lastGuideKey = "";
      this._guideLayer.destroyChildren();
      this._guideLayer.batchDraw();
    }
    if (hadInvalid) {
      this._syncShelfStyles();
      this._shelvesLayer.batchDraw();
    }
  }

  _drawGuides(verticalXs, horizontalYs) {
    const guideKey =
      verticalXs.length === 0 && horizontalYs.length === 0
        ? ""
        : `${verticalXs.join(",")}|${horizontalYs.join(",")}`;
    if (this._lastGuideKey === guideKey) {
      return;
    }
    this._lastGuideKey = guideKey;
    this._guideLayer.destroyChildren();
    if (!this._store || !guideKey) {
      this._guideLayer.batchDraw();
      return;
    }
    const colors = getThemeColors(this._theme);
    const ppm = this._pixelsPerMeter;
    const floorW = this._store.width * ppm;
    const floorH = this._store.height * ppm;

    for (const xM of verticalXs) {
      const xPx = xM * ppm;
      this._guideLayer.add(
        new window.Konva.Line({
          points: [xPx, 0, xPx, floorH],
          stroke: colors.guideLine,
          strokeWidth: CANVAS_CONFIG.GUIDE_STROKE_WIDTH_PX,
          dash: CANVAS_CONFIG.GUIDE_DASH,
        })
      );
    }
    for (const yM of horizontalYs) {
      const yPx = yM * ppm;
      this._guideLayer.add(
        new window.Konva.Line({
          points: [0, yPx, floorW, yPx],
          stroke: colors.guideLine,
          strokeWidth: CANVAS_CONFIG.GUIDE_STROKE_WIDTH_PX,
          dash: CANVAS_CONFIG.GUIDE_DASH,
        })
      );
    }
    this._guideLayer.batchDraw();
  }

  _drawFixtures() {
    for (const group of this._fixtureGroups.values()) {
      group.destroy();
    }
    this._fixtureGroups.clear();
    this._fixtureTransformer.nodes([]);
    this._storageTransformer.nodes([]);

    if (!this._store) {
      this._storageLayer.batchDraw();
      this._fixturesLayer.batchDraw();
      return;
    }

    for (const fixture of this._store.fixtures || []) {
      const group = createFixtureGroup({
        fixture,
        store: this._store,
        pixelsPerMeter: this._pixelsPerMeter,
        theme: this._theme,
        getSnapStep: () => this._getSnapStep(),
        onSelect: (fixtureId) => this._onSelectFixture(fixtureId),
        onCommitRect: (fixtureId, nextRect, prevRect) =>
          this._onCommitFixtureRect(fixtureId, nextRect, prevRect),
        onDragPreview: (preview) => this._onDragPreview(preview),
      });
      this._fixtureGroups.set(fixture.fixture_id, group);
      if (isSolidFixture(fixture)) {
        this._fixturesLayer.add(group);
      } else {
        this._storageLayer.add(group);
      }
    }

    this._storageTransformer.moveToTop();
    this._fixtureTransformer.moveToTop();
    this._syncFixtureStyles();
    this._storageLayer.batchDraw();
    this._fixturesLayer.batchDraw();
  }

  _drawDimensions() {
    this._dimensionsLayer.destroyChildren();
    if (!this._store || !this._showDimensions) {
      this._dimensionsLayer.batchDraw();
      return;
    }
    const segments = computeAisleDimensions(
      this._store,
      Array.from(this._selectedShelfNumbers)
    );
    const colors = getThemeColors(this._theme);
    const ppm = this._pixelsPerMeter;
    const unit = RUNTIME_CONFIG.coordinate_unit;
    const tick = CANVAS_CONFIG.DIM_TICK_HALF_PX;

    for (const seg of segments) {
      const x1 = seg.x1 * ppm;
      const y1 = seg.y1 * ppm;
      const x2 = seg.x2 * ppm;
      const y2 = seg.y2 * ppm;
      const isHoriz = Math.abs(y1 - y2) < FLOAT_TOLERANCE;

      this._dimensionsLayer.add(
        new window.Konva.Line({
          points: [x1, y1, x2, y2],
          stroke: colors.dimLineStroke,
          strokeWidth: CANVAS_CONFIG.DIM_LINE_STROKE_WIDTH_PX,
        }),
        new window.Konva.Line({
          points: isHoriz ? [x1, y1 - tick, x1, y1 + tick] : [x1 - tick, y1, x1 + tick, y1],
          stroke: colors.dimLineStroke,
          strokeWidth: CANVAS_CONFIG.DIM_LINE_STROKE_WIDTH_PX,
        }),
        new window.Konva.Line({
          points: isHoriz ? [x2, y2 - tick, x2, y2 + tick] : [x2 - tick, y2, x2 + tick, y2],
          stroke: colors.dimLineStroke,
          strokeWidth: CANVAS_CONFIG.DIM_LINE_STROKE_WIDTH_PX,
        })
      );

      const textLabel = `${seg.meters}${unit}`;
      const pillW = textLabel.length * 6 + CANVAS_CONFIG.DIM_LABEL_PAD_X * 2;
      const pillH = CANVAS_CONFIG.DIM_FONT_SIZE_PX + CANVAS_CONFIG.DIM_LABEL_PAD_Y * 2;
      const midX = (x1 + x2) / 2;
      const midY = (y1 + y2) / 2;

      this._dimensionsLayer.add(
        new window.Konva.Rect({
          x: midX - pillW / 2,
          y: midY - pillH / 2,
          width: pillW,
          height: pillH,
          fill: colors.dimLineTextBg,
          cornerRadius: 3,
        }),
        new window.Konva.Text({
          x: midX - pillW / 2,
          y: midY - pillH / 2,
          width: pillW,
          height: pillH,
          text: textLabel,
          fontSize: CANVAS_CONFIG.DIM_FONT_SIZE_PX,
          fontStyle: "700",
          fill: colors.dimLineText,
          align: "center",
          verticalAlign: "middle",
        })
      );
    }
    this._dimensionsLayer.batchDraw();
  }

  _drawShelves() {
    for (const group of this._shelfGroups.values()) {
      group.destroy();
    }
    this._shelfGroups.clear();
    this._shelfNodes.clear();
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

    this._dotsVisible = this._shouldShowProductDots();
    this._transformer.moveToTop();
    this._selectionBoxNode.moveToTop();
    this._syncEditCapabilities();
    this._syncShelfStyles();
    this._shelvesLayer.batchDraw();
  }

  _resolveInnerDimensions(widthPx, heightPx, rotation) {
    const isQuarterTurn =
      rotation === ROTATION_CONFIG.QUARTER_TURN_DEG ||
      rotation === ROTATION_CONFIG.THREE_QUARTER_TURN_DEG;
    return {
      innerW: isQuarterTurn ? heightPx : widthPx,
      innerH: isQuarterTurn ? widthPx : heightPx,
    };
  }

  _buildShapeNode(shape, innerW, innerH, colors) {
    if (shape === SHELF_SHAPES.CIRCLE) {
      return new window.Konva.Ellipse({
        name: "shelf-shape",
        x: innerW / CANVAS_CONFIG.CENTER_DIVISOR,
        y: innerH / CANVAS_CONFIG.CENTER_DIVISOR,
        radiusX: innerW / CANVAS_CONFIG.CENTER_DIVISOR,
        radiusY: innerH / CANVAS_CONFIG.CENTER_DIVISOR,
        fill: colors.shelfFill,
        stroke: colors.shelfStroke,
        strokeWidth: CANVAS_CONFIG.SHELF_STROKE_WIDTH_PX,
      });
    }
    if (shape === SHELF_SHAPES.TRIANGLE) {
      return new window.Konva.Line({
        name: "shelf-shape",
        points: [innerW / CANVAS_CONFIG.CENTER_DIVISOR, 0, innerW, innerH, 0, innerH],
        closed: true,
        lineJoin: "round",
        fill: colors.shelfFill,
        stroke: colors.shelfStroke,
        strokeWidth: CANVAS_CONFIG.SHELF_STROKE_WIDTH_PX,
      });
    }
    const cornerRadius =
      shape === SHELF_SHAPES.CAPSULE
        ? Math.min(innerW, innerH) / CANVAS_CONFIG.CENTER_DIVISOR
        : CANVAS_CONFIG.SHELF_CORNER_RADIUS_PX;
    return new window.Konva.Rect({
      name: "shelf-shape",
      x: 0,
      y: 0,
      width: innerW,
      height: innerH,
      fill: colors.shelfFill,
      stroke: colors.shelfStroke,
      strokeWidth: CANVAS_CONFIG.SHELF_STROKE_WIDTH_PX,
      cornerRadius,
    });
  }

  _buildFrontStripe(shape, innerW, innerH, colors) {
    const offset = CANVAS_CONFIG.FRONT_STRIPE_OFFSET_PX;
    if (shape === SHELF_SHAPES.CIRCLE) {
      return new window.Konva.Shape({
        name: "shelf-front-stripe",
        stroke: colors.frontEdgeStripe,
        strokeWidth: CANVAS_CONFIG.FRONT_STRIPE_THICKNESS_PX,
        lineCap: "round",
        listening: false,
        sceneFunc: (ctx, shapeNode) => {
          const cx = innerW / CANVAS_CONFIG.CENTER_DIVISOR;
          const cy = innerH / CANVAS_CONFIG.CENTER_DIVISOR;
          const rx = Math.max(1, cx - offset);
          const ry = Math.max(1, cy - offset);
          const start = CANVAS_CONFIG.FRONT_ARC_START_RAD;
          const end = CANVAS_CONFIG.FRONT_ARC_END_RAD;
          const segs = CANVAS_CONFIG.FRONT_ARC_SEGMENTS;
          ctx.beginPath();
          for (let idx = 0; idx <= segs; idx += 1) {
            const angle = start + ((end - start) * idx) / segs;
            const px = cx + rx * Math.cos(angle);
            const py = cy + ry * Math.sin(angle);
            if (idx === 0) {
              ctx.moveTo(px, py);
            } else {
              ctx.lineTo(px, py);
            }
          }
          ctx.strokeShape(shapeNode);
        },
      });
    }

    const inset =
      shape === SHELF_SHAPES.CAPSULE
        ? Math.min(innerW * CANVAS_CONFIG.CAPSULE_STRIPE_RATIO, innerH / CANVAS_CONFIG.CENTER_DIVISOR)
        : Math.min(CANVAS_CONFIG.FRONT_STRIPE_INSET_PX, innerW / CANVAS_CONFIG.CENTER_DIVISOR);
    const yPos = Math.max(offset, innerH - offset);
    return new window.Konva.Line({
      name: "shelf-front-stripe",
      points: [inset, yPos, Math.max(inset, innerW - inset), yPos],
      stroke: colors.frontEdgeStripe,
      strokeWidth: CANVAS_CONFIG.FRONT_STRIPE_THICKNESS_PX,
      lineCap: "round",
      listening: false,
    });
  }

  _mapProductToShapeCoords(posX, posY, shape, innerW, innerH) {
    const safeX = Number.isFinite(posX) ? posX : 0.5;
    const safeY = Number.isFinite(posY) ? posY : 0.5;

    if (shape === SHELF_SHAPES.CIRCLE) {
      let nx = (safeX - 0.5) * CANVAS_CONFIG.CENTER_DIVISOR;
      let ny = (safeY - 0.5) * CANVAS_CONFIG.CENTER_DIVISOR;
      const dist = Math.hypot(nx, ny);
      if (dist > CANVAS_CONFIG.RADIAL_DOT_MAX_NORM) {
        const scale = CANVAS_CONFIG.RADIAL_DOT_MAX_NORM / dist;
        nx *= scale;
        ny *= scale;
      }
      return {
        x: (nx / CANVAS_CONFIG.CENTER_DIVISOR + 0.5) * innerW,
        y: (ny / CANVAS_CONFIG.CENTER_DIVISOR + 0.5) * innerH,
      };
    }

    if (shape === SHELF_SHAPES.TRIANGLE) {
      const yFrac = clamp(safeY, CANVAS_CONFIG.TRIANGLE_DOT_MIN_Y, CANVAS_CONFIG.TRIANGLE_DOT_MAX_Y);
      const spanW = yFrac * innerW * CANVAS_CONFIG.TRIANGLE_DOT_SPREAD;
      return {
        x: innerW / CANVAS_CONFIG.CENTER_DIVISOR + (safeX - 0.5) * spanW,
        y: yFrac * innerH,
      };
    }

    const minX =
      shape === SHELF_SHAPES.CAPSULE ? CANVAS_CONFIG.CAPSULE_DOT_MIN_X : CANVAS_CONFIG.RECT_DOT_MIN;
    const maxX =
      shape === SHELF_SHAPES.CAPSULE ? CANVAS_CONFIG.CAPSULE_DOT_MAX_X : CANVAS_CONFIG.RECT_DOT_MAX;
    return {
      x: clamp(safeX, minX, maxX) * innerW,
      y: clamp(safeY, CANVAS_CONFIG.RECT_DOT_MIN, CANVAS_CONFIG.RECT_DOT_MAX) * innerH,
    };
  }

  _populateProductDots(dotsGroup, shelf, shape, innerW, innerH, colors) {
    dotsGroup.destroyChildren();
    for (const product of shelf.products || []) {
      const { x, y } = this._mapProductToShapeCoords(
        product.pos_x,
        product.pos_y,
        shape,
        innerW,
        innerH
      );
      const expiryInfo = getProductExpiryInfo(product.expiration_date);
      const fill =
        expiryInfo.status === EXPIRY_STATUS.EXPIRED
          ? colors.dotExpired
          : expiryInfo.status === EXPIRY_STATUS.SOON
            ? colors.dotSoon
            : colors.dotOk;
      dotsGroup.add(
        new window.Konva.Circle({
          x,
          y,
          radius: CANVAS_CONFIG.PRODUCT_DOT_RADIUS_PX,
          fill,
          stroke: colors.dotStroke,
          strokeWidth: CANVAS_CONFIG.PRODUCT_DOT_STROKE_WIDTH_PX,
          listening: false,
        })
      );
    }
  }

  _computeSafeContentLayout(shape, rotation, widthPx, heightPx) {
    const pad = CANVAS_CONFIG.SHELF_LABEL_PADDING_PX;
    const div = CANVAS_CONFIG.CENTER_DIVISOR;
    const btnW = Math.min(
      Math.max(CANVAS_CONFIG.BUTTON_MIN_W_PX, widthPx - pad * div),
      CANVAS_CONFIG.SHELF_BTN_MAX_W_PX
    );
    const btnH = CANVAS_CONFIG.BUTTON_H_PX;

    if (shape === SHELF_SHAPES.CIRCLE) {
      const safeW = Math.max(CANVAS_CONFIG.MIN_SHAPE_TEXT_W_PX, widthPx * CANVAS_CONFIG.CIRCLE_INNER_RATIO);
      const safeH = Math.max(CANVAS_CONFIG.MIN_SHAPE_TEXT_W_PX, heightPx * CANVAS_CONFIG.CIRCLE_INNER_RATIO);
      const safeX = (widthPx - safeW) / div;
      const safeY = (heightPx - safeH) / div;
      const effBtnW = Math.min(btnW, safeW);
      return {
        labelX: safeX,
        labelY: safeY,
        labelW: safeW,
        labelH: Math.max(CANVAS_CONFIG.SHELF_LABEL_MIN_SIZE_PX, safeH - btnH - pad / div),
        labelAlign: "center",
        btnX: (widthPx - effBtnW) / div,
        btnY: safeY + safeH - btnH,
        btnW: effBtnW,
        btnH,
      };
    }

    if (shape === SHELF_SHAPES.TRIANGLE) {
      const safeW = Math.max(
        CANVAS_CONFIG.MIN_SHAPE_TEXT_W_PX,
        widthPx * CANVAS_CONFIG.TRIANGLE_SAFE_WIDTH_RATIO
      );
      const effBtnW = Math.min(btnW, safeW);
      if (rotation === ROTATION_CONFIG.HALF_TURN_DEG) {
        return {
          labelX: (widthPx - safeW) / div,
          labelY: pad,
          labelW: safeW,
          labelH: Math.max(CANVAS_CONFIG.SHELF_LABEL_MIN_SIZE_PX, heightPx * 0.34),
          labelAlign: "center",
          btnX: (widthPx - effBtnW) / div,
          btnY: Math.max(pad, heightPx * CANVAS_CONFIG.TRIANGLE_INV_CENTROID_FACTOR),
          btnW: effBtnW,
          btnH,
        };
      }
      if (rotation === ROTATION_CONFIG.QUARTER_TURN_DEG) {
        return {
          labelX: pad,
          labelY: heightPx * 0.22,
          labelW: Math.max(CANVAS_CONFIG.MIN_SHAPE_TEXT_W_PX, widthPx * 0.58),
          labelH: Math.max(CANVAS_CONFIG.SHELF_LABEL_MIN_SIZE_PX, heightPx * 0.34),
          labelAlign: "left",
          btnX: pad,
          btnY: Math.max(pad, heightPx * 0.78 - btnH),
          btnW: effBtnW,
          btnH,
        };
      }
      if (rotation === ROTATION_CONFIG.THREE_QUARTER_TURN_DEG) {
        const rightW = Math.max(CANVAS_CONFIG.MIN_SHAPE_TEXT_W_PX, widthPx * 0.58);
        return {
          labelX: widthPx - rightW - pad,
          labelY: heightPx * 0.22,
          labelW: rightW,
          labelH: Math.max(CANVAS_CONFIG.SHELF_LABEL_MIN_SIZE_PX, heightPx * 0.34),
          labelAlign: "right",
          btnX: widthPx - effBtnW - pad,
          btnY: Math.max(pad, heightPx * 0.78 - btnH),
          btnW: effBtnW,
          btnH,
        };
      }
      return {
        labelX: (widthPx - safeW) / div,
        labelY: heightPx * 0.3,
        labelW: safeW,
        labelH: Math.max(CANVAS_CONFIG.SHELF_LABEL_MIN_SIZE_PX, heightPx * 0.34),
        labelAlign: "center",
        btnX: (widthPx - effBtnW) / div,
        btnY: Math.max(pad, heightPx - btnH - CANVAS_CONFIG.SHELF_BTN_OFFSET_PX * div),
        btnW: effBtnW,
        btnH,
      };
    }

    const insetX =
      shape === SHELF_SHAPES.CAPSULE
        ? Math.min(widthPx * CANVAS_CONFIG.CAPSULE_STRIPE_RATIO, heightPx / div) / div + pad
        : pad;
    const availW = Math.max(CANVAS_CONFIG.SHELF_LABEL_MIN_SIZE_PX, widthPx - insetX * div);
    const offset = CANVAS_CONFIG.SHELF_BTN_OFFSET_PX;
    return {
      labelX: insetX,
      labelY: pad,
      labelW: availW,
      labelH: Math.max(
        CANVAS_CONFIG.SHELF_LABEL_MIN_SIZE_PX,
        heightPx - CANVAS_CONFIG.SHELF_LABEL_BOTTOM_RESERVE_PX
      ),
      labelAlign: shape === SHELF_SHAPES.CAPSULE ? "center" : "left",
      btnX: Math.max(CANVAS_CONFIG.SHELF_BTN_MIN_EDGE_PX, widthPx - btnW - offset),
      btnY: Math.max(CANVAS_CONFIG.SHELF_BTN_MIN_EDGE_PX, heightPx - btnH - offset),
      btnW,
      btnH,
    };
  }

  _createShelfGroup(shelf) {
    const ppm = this._pixelsPerMeter;
    const widthPx = shelf.width * ppm;
    const heightPx = shelf.height * ppm;
    const shape = shelf.shape || SHELF_SHAPES.RECTANGLE;
    const rotation = shelf.rotation || 0;
    const colors = getThemeColors(this._theme);
    const { innerW, innerH } = this._resolveInnerDimensions(widthPx, heightPx, rotation);

    const group = new window.Konva.Group({
      x: shelf.x * ppm,
      y: shelf.y * ppm,
      draggable: false,
      dragBoundFunc: (pos) => this._boundShelfDrag(group, shelf, pos),
    });

    const boundsRect = new window.Konva.Rect({
      name: "shelf-bounds",
      x: 0,
      y: 0,
      width: widthPx,
      height: heightPx,
      opacity: 0,
      listening: false,
    });

    const rotGroup = new window.Konva.Group({
      name: "shelf-rot-group",
      x: widthPx / CANVAS_CONFIG.CENTER_DIVISOR,
      y: heightPx / CANVAS_CONFIG.CENTER_DIVISOR,
      offsetX: innerW / CANVAS_CONFIG.CENTER_DIVISOR,
      offsetY: innerH / CANVAS_CONFIG.CENTER_DIVISOR,
      rotation,
    });

    const shapeNode = this._buildShapeNode(shape, innerW, innerH, colors);
    const frontStripe = this._buildFrontStripe(shape, innerW, innerH, colors);
    const dotsGroup = new window.Konva.Group({
      name: "shelf-product-dots",
      listening: false,
      visible: this._shouldShowProductDots(),
    });
    this._populateProductDots(dotsGroup, shelf, shape, innerW, innerH, colors);

    rotGroup.add(shapeNode);
    rotGroup.add(frontStripe);
    rotGroup.add(dotsGroup);

    const layout = this._computeSafeContentLayout(shape, rotation, widthPx, heightPx);
    const iconSymbol = SHELF_ICON_SYMBOLS[shelf.icon] || "";
    const labelPrefix = iconSymbol ? `${iconSymbol} #${shelf.shelf_number}` : `#${shelf.shelf_number}`;
    const labelText = new window.Konva.Text({
      name: "shelf-label",
      x: layout.labelX,
      y: layout.labelY,
      width: layout.labelW,
      height: layout.labelH,
      align: layout.labelAlign,
      text: `${labelPrefix} ${shelf.label}`,
      fontSize: CANVAS_CONFIG.SHELF_LABEL_FONT_SIZE_PX,
      fontStyle: "600",
      fill: colors.shelfText,
      wrap: "word",
      ellipsis: true,
      listening: false,
    });

    const productsBtn = this._createShelfProductsButton(shelf, layout, colors);
    const badgeR = CANVAS_CONFIG.ALERT_BADGE_RADIUS_PX;
    const alertBadge = new window.Konva.Group({
      name: "shelf-alert-badge",
      x: Math.max(badgeR, widthPx - badgeR - 2),
      y: badgeR + 2,
      visible: false,
      listening: false,
    });
    const alertBg = new window.Konva.Circle({
      name: "shelf-alert-badge-bg",
      radius: badgeR,
      fill: colors.shelfExpiredStroke,
    });
    const alertText = new window.Konva.Text({
      name: "shelf-alert-badge-text",
      x: -badgeR,
      y: -badgeR,
      width: badgeR * 2,
      height: badgeR * 2,
      text: "!",
      fontSize: CANVAS_CONFIG.ALERT_BADGE_FONT_PX,
      fontStyle: "800",
      fill: colors.alertBadgeText,
      align: "center",
      verticalAlign: "middle",
    });
    alertBadge.add(alertBg, alertText);

    group.add(boundsRect);
    group.add(rotGroup);
    group.add(labelText);
    group.add(productsBtn);
    group.add(alertBadge);

    this._shelfNodes.set(shelf.shelf_number, {
      boundsNode: boundsRect,
      rotGroup,
      shapeNode,
      frontStripe,
      dotsGroup,
      labelNode: labelText,
      btnGroup: productsBtn,
      btnBg: productsBtn.findOne(".shelf-products-btn-bg"),
      btnText: productsBtn.findOne(".shelf-products-btn-text"),
      alertBadge,
      alertBg,
      lastStyleKey: null,
    });

    group.setAttr("shelfNumber", shelf.shelf_number);
    group.setAttr("shelfShape", shape);
    group.setAttr("shelfRotation", rotation);
    group.setAttr("shelfColor", shelf.color || SHELF_COLORS.EMERALD);
    group.setAttr("expiryStatus", getShelfExpiryStatus(shelf));
    group.setAttr("shelfRect", {
      x: shelf.x,
      y: shelf.y,
      width: shelf.width,
      height: shelf.height,
    });

    group.on("click tap", (evt) => {
      evt.cancelBubble = true;
      const isShift = Boolean(evt.evt?.shiftKey);
      if (this._isEditMode && (this._isMultiSelectMode || isShift)) {
        const nextSet = new Set(this._selectedShelfNumbers);
        if (nextSet.has(shelf.shelf_number)) {
          nextSet.delete(shelf.shelf_number);
        } else {
          nextSet.add(shelf.shelf_number);
        }
        this._onSelectShelves(Array.from(nextSet));
        return;
      }
      this._onSelectShelf(shelf.shelf_number);
    });

    group.on("dragstart", () => {
      this._onSelectShelf(shelf.shelf_number);
    });

    group.on("dragend", () => {
      this._clearGuides();
      this._onDragPreview(null);
      if (this._suppressNextDragEnd) {
        this._suppressNextDragEnd = false;
        this._restoreShelfGroupGeometry(group, group.getAttr("shelfRect"));
        this._syncShelfStyles();
        return;
      }
      this._handleShelfGeometryCommit(group, shelf.shelf_number);
    });

    group.on("transform", () => {
      this._handleLiveTransformPreview(group, shelf.shelf_number);
    });

    group.on("transformend", () => {
      this._clearGuides();
      this._onDragPreview(null);
      if (this._suppressNextTransformEnd) {
        this._suppressNextTransformEnd = false;
        this._restoreShelfGroupGeometry(group, group.getAttr("shelfRect"));
        this._syncShelfStyles();
        return;
      }
      this._handleShelfGeometryCommit(group, shelf.shelf_number);
    });

    return group;
  }

  _createShelfProductsButton(shelf, layout, colors) {
    const itemCount = (shelf.products || []).length;
    const btnGroup = new window.Konva.Group({
      name: "shelf-products-btn",
      x: layout.btnX,
      y: layout.btnY,
    });

    const btnBg = new window.Konva.Rect({
      name: "shelf-products-btn-bg",
      x: 0,
      y: 0,
      width: layout.btnW,
      height: layout.btnH,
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
      width: layout.btnW,
      height: layout.btnH,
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

  _computeCandidateRectFromGroup(group) {
    const refs = this._shelfNodes.get(group.getAttr("shelfNumber"));
    const boundsNode = refs?.boundsNode || group.findOne(".shelf-bounds");
    if (!boundsNode || !this._store) {
      return null;
    }
    const ppm = this._pixelsPerMeter;
    const step = this._getSnapStep();
    const limits = RUNTIME_CONFIG.shelf_limits;

    const rawW = (boundsNode.width() * group.scaleX()) / ppm;
    const rawH = (boundsNode.height() * group.scaleY()) / ppm;
    const nextW = clamp(snapToGrid(rawW, step), limits.min_width_m, limits.max_width_m);
    const nextH = clamp(snapToGrid(rawH, step), limits.min_height_m, limits.max_height_m);

    const rawX = group.x() / ppm;
    const rawY = group.y() / ppm;
    const nextX = clamp(snapToGrid(rawX, step), 0, Math.max(0, this._store.width - nextW));
    const nextY = clamp(snapToGrid(rawY, step), 0, Math.max(0, this._store.height - nextH));

    return { x: nextX, y: nextY, width: nextW, height: nextH };
  }

  _handleLiveTransformPreview(group, shelfNumber) {
    if (!this._store) {
      return;
    }
    const candidate = this._computeCandidateRectFromGroup(group);
    if (!candidate) {
      return;
    }
    const previewKey = `${shelfNumber}:${candidate.x}:${candidate.y}:${candidate.width}:${candidate.height}`;
    if (this._lastPreviewKey === previewKey) {
      return;
    }
    this._lastPreviewKey = previewKey;

    const err = validateShelfInStore({
      store: this._store,
      shelfNumber,
      rect: candidate,
    });
    const nextInvalid = err ? shelfNumber : null;
    if (this._liveInvalidShelf !== nextInvalid) {
      this._liveInvalidShelf = nextInvalid;
      this._syncShelfStyles();
      this._shelvesLayer.batchDraw();
    }
    this._onDragPreview({
      shelfNumber,
      rect: candidate,
      isValid: !err,
      error: err,
    });
  }

  _handleShelfGeometryCommit(group, shelfNumber) {
    if (!this._store) {
      return;
    }
    const nextRect = this._computeCandidateRectFromGroup(group);
    const prevRect = group.getAttr("shelfRect");
    if (!nextRect || !prevRect) {
      return;
    }

    group.scale({
      x: CANVAS_CONFIG.DEFAULT_STAGE_SCALE,
      y: CANVAS_CONFIG.DEFAULT_STAGE_SCALE,
    });
    this._restoreShelfGroupGeometry(group, nextRect);

    const unchanged =
      Math.abs(nextRect.x - prevRect.x) < FLOAT_TOLERANCE &&
      Math.abs(nextRect.y - prevRect.y) < FLOAT_TOLERANCE &&
      Math.abs(nextRect.width - prevRect.width) < FLOAT_TOLERANCE &&
      Math.abs(nextRect.height - prevRect.height) < FLOAT_TOLERANCE;
    if (unchanged) {
      this._syncShelfStyles();
      return;
    }

    this._onCommitShelfRect(shelfNumber, nextRect, prevRect);
  }

  _restoreShelfGroupGeometry(group, rect) {
    const ppm = this._pixelsPerMeter;
    const widthPx = rect.width * ppm;
    const heightPx = rect.height * ppm;
    const shelfNumber = group.getAttr("shelfNumber");
    const refs = this._shelfNodes.get(shelfNumber);

    group.position({ x: rect.x * ppm, y: rect.y * ppm });
    group.scale({
      x: CANVAS_CONFIG.DEFAULT_STAGE_SCALE,
      y: CANVAS_CONFIG.DEFAULT_STAGE_SCALE,
    });

    const boundsNode = refs?.boundsNode || group.findOne(".shelf-bounds");
    const sizeChanged =
      !boundsNode ||
      Math.abs(boundsNode.width() - widthPx) > FLOAT_TOLERANCE ||
      Math.abs(boundsNode.height() - heightPx) > FLOAT_TOLERANCE;

    if (sizeChanged) {
      const shape = group.getAttr("shelfShape") || SHELF_SHAPES.RECTANGLE;
      const rotation = group.getAttr("shelfRotation") || 0;
      const colors = getThemeColors(this._theme);
      const { innerW, innerH } = this._resolveInnerDimensions(widthPx, heightPx, rotation);

      if (boundsNode) {
        boundsNode.size({ width: widthPx, height: heightPx });
      }

      const rotGroup = refs?.rotGroup || group.findOne(".shelf-rot-group");
      if (rotGroup) {
        rotGroup.position({
          x: widthPx / CANVAS_CONFIG.CENTER_DIVISOR,
          y: heightPx / CANVAS_CONFIG.CENTER_DIVISOR,
        });
        rotGroup.offset({
          x: innerW / CANVAS_CONFIG.CENTER_DIVISOR,
          y: innerH / CANVAS_CONFIG.CENTER_DIVISOR,
        });
        rotGroup.rotation(rotation);

        const oldShape = refs?.shapeNode || rotGroup.findOne(".shelf-shape");
        const oldStripe = refs?.frontStripe || rotGroup.findOne(".shelf-front-stripe");
        const dotsGroup = refs?.dotsGroup || rotGroup.findOne(".shelf-product-dots");
        if (oldShape) {
          oldShape.destroy();
        }
        if (oldStripe) {
          oldStripe.destroy();
        }
        const nextShape = this._buildShapeNode(shape, innerW, innerH, colors);
        const nextStripe = this._buildFrontStripe(shape, innerW, innerH, colors);
        rotGroup.add(nextShape);
        rotGroup.add(nextStripe);
        if (refs) {
          refs.shapeNode = nextShape;
          refs.frontStripe = nextStripe;
          refs.lastStyleKey = null;
        }
        if (dotsGroup) {
          const shelfData = (this._store?.shelves || []).find(
            (item) => item.shelf_number === shelfNumber
          );
          if (shelfData) {
            this._populateProductDots(dotsGroup, shelfData, shape, innerW, innerH, colors);
          }
          dotsGroup.moveToTop();
        }
      }

      const layout = this._computeSafeContentLayout(shape, rotation, widthPx, heightPx);
      const labelNode = refs?.labelNode || group.findOne(".shelf-label");
      if (labelNode) {
        labelNode.position({ x: layout.labelX, y: layout.labelY });
        labelNode.size({ width: layout.labelW, height: layout.labelH });
        labelNode.align(layout.labelAlign);
      }

      const btnGroup = refs?.btnGroup || group.findOne(".shelf-products-btn");
      const btnBg = refs?.btnBg || group.findOne(".shelf-products-btn-bg");
      const btnText = refs?.btnText || group.findOne(".shelf-products-btn-text");
      if (btnGroup && btnBg && btnText) {
        btnGroup.position({ x: layout.btnX, y: layout.btnY });
        btnBg.size({ width: layout.btnW, height: layout.btnH });
        btnText.size({ width: layout.btnW, height: layout.btnH });
      }

      const alertBadge = refs?.alertBadge || group.findOne(".shelf-alert-badge");
      if (alertBadge) {
        const badgeR = CANVAS_CONFIG.ALERT_BADGE_RADIUS_PX;
        alertBadge.position({ x: Math.max(badgeR, widthPx - badgeR - 2), y: badgeR + 2 });
      }
    }

    this._transformer.forceUpdate();
    this._syncShelfStyles();
    this._shelvesLayer.batchDraw();
  }

  _findAlignmentForAxis(shelfNumber, candStart, candSpan, isXAxis) {
    const candCenter = candStart + candSpan / CANVAS_CONFIG.CENTER_DIVISOR;
    const candEnd = candStart + candSpan;
    const candPoints = [candStart, candCenter, candEnd];
    const tol = this._snapToGrid ? FLOAT_TOLERANCE : CANVAS_CONFIG.GUIDE_ALIGN_TOLERANCE_M;

    let bestDelta = null;
    let bestLine = null;
    for (const other of this._store.shelves || []) {
      if (other.shelf_number === shelfNumber) {
        continue;
      }
      const otherStart = isXAxis ? other.x : other.y;
      const otherSpan = isXAxis ? other.width : other.height;
      const otherPoints = [
        otherStart,
        otherStart + otherSpan / CANVAS_CONFIG.CENTER_DIVISOR,
        otherStart + otherSpan,
      ];
      for (const cp of candPoints) {
        for (const op of otherPoints) {
          const delta = op - cp;
          if (Math.abs(delta) <= tol) {
            if (bestDelta === null || Math.abs(delta) < Math.abs(bestDelta)) {
              bestDelta = delta;
              bestLine = op;
            }
          }
        }
      }
    }
    return { bestDelta, bestLine };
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
    const step = this._getSnapStep();
    const currentRect = group.getAttr("shelfRect") || shelf;

    let candX = snapToGrid(local.x / ppm, step);
    let candY = snapToGrid(local.y / ppm, step);

    const alignX = this._findAlignmentForAxis(
      shelf.shelf_number,
      candX,
      currentRect.width,
      true
    );
    const alignY = this._findAlignmentForAxis(
      shelf.shelf_number,
      candY,
      currentRect.height,
      false
    );

    if (!this._snapToGrid && alignX.bestDelta !== null) {
      candX += alignX.bestDelta;
    }
    if (!this._snapToGrid && alignY.bestDelta !== null) {
      candY += alignY.bestDelta;
    }

    candX = clamp(candX, 0, Math.max(0, this._store.width - currentRect.width));
    candY = clamp(candY, 0, Math.max(0, this._store.height - currentRect.height));

    const vGuides = alignX.bestLine !== null ? [alignX.bestLine] : [];
    const hGuides = alignY.bestLine !== null ? [alignY.bestLine] : [];
    this._drawGuides(vGuides, hGuides);

    const previewKey = `${shelf.shelf_number}:${candX}:${candY}:${currentRect.width}:${currentRect.height}`;
    if (this._lastPreviewKey !== previewKey) {
      this._lastPreviewKey = previewKey;
      const candidateRect = {
        x: candX,
        y: candY,
        width: currentRect.width,
        height: currentRect.height,
      };
      const err = validateShelfInStore({
        store: this._store,
        shelfNumber: shelf.shelf_number,
        rect: candidateRect,
      });
      const nextInvalid = err ? shelf.shelf_number : null;
      if (this._liveInvalidShelf !== nextInvalid) {
        this._liveInvalidShelf = nextInvalid;
        this._syncShelfStyles();
      }
      this._onDragPreview({
        shelfNumber: shelf.shelf_number,
        rect: candidateRect,
        isValid: !err,
        error: err,
      });
    }

    return parentTransform.point({ x: candX * ppm, y: candY * ppm });
  }

  _boundTransformBox(oldBox, newBox, isFixture = false) {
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

    const limits = isFixture ? RUNTIME_CONFIG.fixture_limits : RUNTIME_CONFIG.shelf_limits;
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
    const isSingleShelfSelected = this._selectedShelfNumbers.size === 1;
    for (const [shelfNumber, group] of this._shelfGroups.entries()) {
      const isSaving = this._savingShelves.has(shelfNumber);
      const canDrag = this._isEditMode && !isSaving && !this._isPinching;
      group.draggable(canDrag);
      if (isSingleShelfSelected && shelfNumber === this._selectedShelfNumber && canDrag) {
        attachedGroup = group;
      }
    }
    this._transformer.nodes(attachedGroup ? [attachedGroup] : []);

    let attachedSolidFix = null;
    let attachedStorageFix = null;
    for (const [fixtureId, group] of this._fixtureGroups.entries()) {
      const isSaving = this._savingFixtures.has(fixtureId);
      const canDrag = this._isEditMode && !isSaving && !this._isPinching;
      group.draggable(canDrag);
      if (fixtureId === this._selectedFixtureId && canDrag) {
        const isSolid = group.getAttr("fixtureType") !== "storage_zone";
        if (isSolid) {
          attachedSolidFix = group;
        } else {
          attachedStorageFix = group;
        }
      }
    }
    this._fixtureTransformer.nodes(attachedSolidFix ? [attachedSolidFix] : []);
    this._storageTransformer.nodes(attachedStorageFix ? [attachedStorageFix] : []);
  }

  _syncFixtureStyles() {
    if (!this._store) {
      return;
    }
    for (const fixture of this._store.fixtures || []) {
      const group = this._fixtureGroups.get(fixture.fixture_id);
      if (!group) {
        continue;
      }
      syncFixtureGroupStyle({
        group,
        fixture,
        theme: this._theme,
        isSelected: fixture.fixture_id === this._selectedFixtureId,
        isSaving: this._savingFixtures.has(fixture.fixture_id),
      });
    }
  }

  _syncShelfStyles() {
    const colors = getThemeColors(this._theme);
    for (const [shelfNumber, group] of this._shelfGroups.entries()) {
      const refs = this._shelfNodes.get(shelfNumber);
      const shapeNode = refs?.shapeNode || group.findOne(".shelf-shape");
      if (!shapeNode) {
        continue;
      }
      const isSaving = this._savingShelves.has(shelfNumber);
      const isSelected = this._selectedShelfNumbers.has(shelfNumber);
      const isMulti = this._selectedShelfNumbers.size > 1 && isSelected;
      const isHighlighted = this._highlightedShelves.has(shelfNumber);
      const isInvalid = this._liveInvalidShelf === shelfNumber;
      const expiryStatus = group.getAttr("expiryStatus") || EXPIRY_STATUS.OK;
      const shelfColor = group.getAttr("shelfColor") || SHELF_COLORS.EMERALD;

      const styleKey = [
        this._theme,
        shelfColor,
        isSaving ? 1 : 0,
        isSelected ? 1 : 0,
        isMulti ? 1 : 0,
        isHighlighted ? 1 : 0,
        isInvalid ? 1 : 0,
        expiryStatus,
      ].join(":");
      if (refs && refs.lastStyleKey === styleKey) {
        continue;
      }
      if (refs) {
        refs.lastStyleKey = styleKey;
      }

      if (refs?.alertBadge && refs?.alertBg) {
        const showAlert = expiryStatus === EXPIRY_STATUS.EXPIRED || expiryStatus === EXPIRY_STATUS.SOON;
        refs.alertBadge.visible(showAlert);
        refs.alertBg.fill(
          expiryStatus === EXPIRY_STATUS.EXPIRED ? colors.shelfExpiredStroke : colors.shelfWarningStroke
        );
      }

      if (isInvalid) {
        shapeNode.fill(colors.invalidFill);
        shapeNode.stroke(colors.invalidStroke);
        shapeNode.strokeWidth(CANVAS_CONFIG.SHELF_SELECTED_STROKE_WIDTH_PX);
        shapeNode.dash(CANVAS_CONFIG.INVALID_DASH);
        shapeNode.shadowBlur(0);
        shapeNode.shadowOpacity(0);
        continue;
      }

      shapeNode.dash([]);
      const presetColors = getShelfStyleColors(shelfColor, this._theme);
      let fillColor = isSelected ? presetColors.selectedFill : presetColors.fill;
      let strokeColor = isSelected ? presetColors.selectedStroke : presetColors.stroke;
      let strokeW = isSelected
        ? CANVAS_CONFIG.SHELF_SELECTED_STROKE_WIDTH_PX
        : CANVAS_CONFIG.SHELF_STROKE_WIDTH_PX;

      if (isSaving) {
        fillColor = colors.shelfSavingFill;
      } else if (expiryStatus === EXPIRY_STATUS.EXPIRED) {
        // Keep red expiry border dominant over every shelf preset color.
        strokeColor = colors.shelfExpiredStroke;
        strokeW = CANVAS_CONFIG.EXPIRY_RING_WIDTH_PX;
      } else if (expiryStatus === EXPIRY_STATUS.SOON) {
        // Keep amber expiry border dominant over every shelf preset color.
        strokeColor = colors.shelfWarningStroke;
        strokeW = CANVAS_CONFIG.EXPIRY_RING_WIDTH_PX;
      }

      if (isHighlighted) {
        strokeColor = colors.shelfMatchStroke;
        strokeW = CANVAS_CONFIG.SHELF_HIGHLIGHT_STROKE_WIDTH_PX;
      } else if (isMulti && expiryStatus === EXPIRY_STATUS.OK) {
        strokeColor = colors.multiSelectStroke;
        strokeW = CANVAS_CONFIG.MULTI_SELECT_STROKE_WIDTH_PX;
      }

      shapeNode.fill(fillColor);
      shapeNode.stroke(strokeColor);
      shapeNode.strokeWidth(strokeW);
      shapeNode.shadowColor(
        expiryStatus === EXPIRY_STATUS.EXPIRED
          ? colors.shelfExpiredStroke
          : expiryStatus === EXPIRY_STATUS.SOON
            ? colors.shelfWarningStroke
            : colors.shelfMatchStroke
      );
      shapeNode.shadowBlur(
        isHighlighted
          ? CANVAS_CONFIG.SHELF_HIGHLIGHT_SHADOW_BLUR_PX
          : expiryStatus !== EXPIRY_STATUS.OK
            ? 5
            : 0
      );
      shapeNode.shadowOpacity(
        isHighlighted
          ? CANVAS_CONFIG.SHELF_HIGHLIGHT_SHADOW_OPACITY
          : expiryStatus !== EXPIRY_STATUS.OK
            ? 0.35
            : 0
      );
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
    this._syncProductDotsLod();
    this._stage.batchDraw();
  }

  _bindStageEvents() {
    this._stage.on("click tap", (evt) => {
      if (evt.target === this._stage && !this._boxSelectStart) {
        this._onSelectShelf(null);
      }
    });

    // Desktop Shift+drag rubber-band multi-select on empty stage.
    this._stage.on("mousedown", (evt) => {
      if (evt.target !== this._stage || !this._isEditMode || !evt.evt?.shiftKey) {
        return;
      }
      const pos = this._shelvesLayer.getRelativePointerPosition();
      if (!pos) {
        return;
      }
      this._stage.draggable(false);
      this._boxSelectStart = pos;
      this._selectionBoxNode.position(pos);
      this._selectionBoxNode.size({ width: 0, height: 0 });
      this._selectionBoxNode.visible(true);
    });

    this._stage.on("mousemove", () => {
      if (!this._boxSelectStart) {
        return;
      }
      const pos = this._shelvesLayer.getRelativePointerPosition();
      if (!pos) {
        return;
      }
      this._selectionBoxNode.setAttrs({
        x: Math.min(this._boxSelectStart.x, pos.x),
        y: Math.min(this._boxSelectStart.y, pos.y),
        width: Math.abs(pos.x - this._boxSelectStart.x),
        height: Math.abs(pos.y - this._boxSelectStart.y),
      });
      this._shelvesLayer.batchDraw();
    });

    this._stage.on("mouseup", () => {
      if (!this._boxSelectStart) {
        return;
      }
      const start = this._boxSelectStart;
      this._boxSelectStart = null;
      this._stage.draggable(true);
      const boxPx = {
        x: this._selectionBoxNode.x(),
        y: this._selectionBoxNode.y(),
        width: this._selectionBoxNode.width(),
        height: this._selectionBoxNode.height(),
      };
      this._selectionBoxNode.visible(false);
      this._shelvesLayer.batchDraw();

      if (
        Math.hypot(boxPx.width, boxPx.height) < CANVAS_CONFIG.SELECTION_MIN_DRAG_PX ||
        !this._store
      ) {
        void start;
        return;
      }
      const ppm = this._pixelsPerMeter;
      const boxM = {
        x: boxPx.x / ppm,
        y: boxPx.y / ppm,
        width: boxPx.width / ppm,
        height: boxPx.height / ppm,
      };
      const matched = (this._store.shelves || [])
        .filter((s) => rectsOverlap(boxM, s))
        .map((s) => s.shelf_number);
      this._onSelectShelves(matched);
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
    // Cancel active shelf/fixture drag or transform without triggering an API update.
    if (this._transformer.isTransforming()) {
      this._suppressNextTransformEnd = true;
      this._transformer.stopTransform();
    }
    for (const transformer of [this._fixtureTransformer, this._storageTransformer]) {
      if (transformer.isTransforming()) {
        for (const node of transformer.nodes()) {
          node.setAttr("suppressPinchCommit", true);
        }
        transformer.stopTransform();
      }
    }
    for (const group of this._shelfGroups.values()) {
      if (group.isDragging()) {
        this._suppressNextDragEnd = true;
        group.stopDrag();
      }
    }
    for (const group of this._fixtureGroups.values()) {
      if (group.isDragging()) {
        group.setAttr("suppressPinchCommit", true);
        group.stopDrag();
      }
    }
    this._clearGuides();
    this._onDragPreview(null);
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
    this._syncProductDotsLod();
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
        const nextW = Math.max(CANVAS_CONFIG.MIN_STAGE_SIZE_PX, this._container.clientWidth);
        const nextH = Math.max(CANVAS_CONFIG.MIN_STAGE_SIZE_PX, this._container.clientHeight);
        if (nextW === this._stage.width() && nextH === this._stage.height()) {
          return;
        }
        this._recomputeLayout();
        this._drawGrid();
        this._drawFixtures();
        this._drawShelves();
        this._drawDimensions();
      });
    });
    this._resizeObserver.observe(this._container);
  }
}