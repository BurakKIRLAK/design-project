/** Konva.js CAD renderer and interaction controller for store fixtures. */

import {
  CANVAS_CONFIG,
  FIXTURE_LABELS,
  FIXTURE_OPEN_SIDES,
  FIXTURE_TYPES,
  FLOAT_TOLERANCE,
  ROTATION_CONFIG,
  RUNTIME_CONFIG,
  getThemeColors,
} from "./constants.js";
import {
  clamp,
  getFixtureClearanceRect,
  isSolidFixture,
  snapToGrid,
  validateFixtureInStore,
} from "./helpers.js";

function getFixturePalette(fixtureType, colors) {
  if (fixtureType === FIXTURE_TYPES.FIRE_EXIT) {
    return {
      fill: colors.fixtureFireFill,
      stroke: colors.fixtureFireStroke,
      arcStroke: colors.fixtureFireStroke,
      arcFill: colors.fixtureFireClearance,
    };
  }
  if (fixtureType === FIXTURE_TYPES.CHECKOUT) {
    return {
      fill: colors.fixtureCheckoutFill,
      stroke: colors.fixtureCheckoutStroke,
      arcStroke: colors.fixtureCheckoutStroke,
      arcFill: "transparent",
    };
  }
  if (fixtureType === FIXTURE_TYPES.STORAGE_ZONE) {
    return {
      fill: colors.fixtureStorageFill,
      stroke: colors.fixtureStorageStroke,
      arcStroke: colors.fixtureStorageStroke,
      arcFill: "transparent",
    };
  }
  return {
    fill: colors.fixtureDoorFill,
    stroke: colors.fixtureDoorStroke,
    arcStroke: colors.fixtureArcStroke,
    arcFill: colors.fixtureArcFill,
  };
}

function addSwingArcNodes({ group, fixture, clearance, widthPx, heightPx, ppm, palette }) {
  if (!clearance) {
    return;
  }
  const rotation = Number(fixture.rotation) || 0;
  const isRightHinge = fixture.open_side === FIXTURE_OPEN_SIDES.RIGHT;
  const isFire = fixture.fixture_type === FIXTURE_TYPES.FIRE_EXIT;
  const clearX = (clearance.x - fixture.x) * ppm;
  const clearY = (clearance.y - fixture.y) * ppm;
  const clearW = clearance.width * ppm;
  const clearH = clearance.height * ppm;

  if (isFire) {
    group.add(
      new window.Konva.Rect({
        x: clearX,
        y: clearY,
        width: clearW,
        height: clearH,
        fill: palette.arcFill,
        stroke: palette.arcStroke,
        strokeWidth: CANVAS_CONFIG.DOOR_ARC_STROKE_WIDTH_PX,
        dash: CANVAS_CONFIG.FIRE_CLEARANCE_DASH,
        listening: false,
      })
    );
  }

  let hingeX = 0;
  let hingeY = heightPx;
  let tipX = 0;
  let tipY = heightPx;
  let radius = clearH;
  let startAngle = 0;
  let endAngle = Math.PI / 2;
  let anticlockwise = false;

  if (rotation === 0) {
    radius = clearH;
    hingeX = isRightHinge ? widthPx : 0;
    hingeY = heightPx;
    tipX = hingeX;
    tipY = heightPx + radius;
    startAngle = isRightHinge ? Math.PI : Math.PI / 2;
    endAngle = isRightHinge ? Math.PI / 2 : 0;
    anticlockwise = true;
  } else if (rotation === ROTATION_CONFIG.HALF_TURN_DEG) {
    radius = clearH;
    hingeX = isRightHinge ? widthPx : 0;
    hingeY = 0;
    tipX = hingeX;
    tipY = -radius;
    startAngle = isRightHinge ? Math.PI : -Math.PI / 2;
    endAngle = isRightHinge ? -Math.PI / 2 : 0;
    anticlockwise = false;
  } else if (rotation === ROTATION_CONFIG.QUARTER_TURN_DEG) {
    radius = clearW;
    hingeX = 0;
    hingeY = isRightHinge ? heightPx : 0;
    tipX = -radius;
    tipY = hingeY;
    startAngle = isRightHinge ? -Math.PI / 2 : Math.PI;
    endAngle = isRightHinge ? -Math.PI : Math.PI / 2;
    anticlockwise = true;
  } else {
    radius = clearW;
    hingeX = widthPx;
    hingeY = isRightHinge ? heightPx : 0;
    tipX = widthPx + radius;
    tipY = hingeY;
    startAngle = isRightHinge ? -Math.PI / 2 : 0;
    endAngle = isRightHinge ? 0 : Math.PI / 2;
    anticlockwise = false;
  }

  group.add(
    new window.Konva.Shape({
      fill: isFire ? "transparent" : palette.arcFill,
      stroke: palette.arcStroke,
      strokeWidth: CANVAS_CONFIG.DOOR_ARC_STROKE_WIDTH_PX,
      dash: CANVAS_CONFIG.FIRE_CLEARANCE_DASH,
      listening: false,
      sceneFunc: (ctx, shapeNode) => {
        ctx.beginPath();
        ctx.moveTo(hingeX, hingeY);
        ctx.lineTo(tipX, tipY);
        ctx.arc(hingeX, hingeY, radius, startAngle, endAngle, anticlockwise);
        ctx.closePath();
        ctx.fillStrokeShape(shapeNode);
      },
    })
  );

  group.add(
    new window.Konva.Line({
      points: [hingeX, hingeY, tipX, tipY],
      stroke: palette.stroke,
      strokeWidth: CANVAS_CONFIG.DOOR_LEAF_STROKE_WIDTH_PX,
      lineCap: "round",
      listening: false,
    })
  );
}

function addSlidingTrackNodes({ group, fixture, widthPx, heightPx, palette }) {
  const isVertical =
    Number(fixture.rotation) === ROTATION_CONFIG.QUARTER_TURN_DEG ||
    Number(fixture.rotation) === ROTATION_CONFIG.THREE_QUARTER_TURN_DEG;
  const openRight = fixture.open_side === FIXTURE_OPEN_SIDES.RIGHT;

  if (isVertical) {
    const midX = widthPx / CANVAS_CONFIG.CENTER_DIVISOR;
    const leafY = openRight ? heightPx * 0.28 : 0;
    group.add(
      new window.Konva.Line({
        points: [midX - 2, 2, midX - 2, heightPx - 2],
        stroke: palette.stroke,
        strokeWidth: 1,
        listening: false,
      }),
      new window.Konva.Line({
        points: [midX + 2, leafY + 2, midX + 2, leafY + heightPx * 0.72 - 2],
        stroke: palette.stroke,
        strokeWidth: CANVAS_CONFIG.DOOR_LEAF_STROKE_WIDTH_PX,
        listening: false,
      })
    );
    return;
  }

  const midY = heightPx / CANVAS_CONFIG.CENTER_DIVISOR;
  const leafX = openRight ? widthPx * 0.28 : 0;
  group.add(
    new window.Konva.Line({
      points: [2, midY - 2, widthPx - 2, midY - 2],
      stroke: palette.stroke,
      strokeWidth: 1,
      listening: false,
    }),
    new window.Konva.Line({
      points: [leafX + 2, midY + 2, leafX + widthPx * 0.72 - 2, midY + 2],
      stroke: palette.stroke,
      strokeWidth: CANVAS_CONFIG.DOOR_LEAF_STROKE_WIDTH_PX,
      listening: false,
    })
  );
}

function addCheckoutDetailNodes({ group, widthPx, heightPx, palette }) {
  const beltH = Math.max(4, heightPx * 0.28);
  group.add(
    new window.Konva.Rect({
      x: 4,
      y: heightPx - beltH - 4,
      width: Math.max(8, widthPx - 8),
      height: beltH,
      fill: palette.stroke,
      opacity: 0.22,
      cornerRadius: 2,
      listening: false,
    })
  );
}

/** Build Konva group representing an architectural store fixture. */
export function createFixtureGroup({
  fixture,
  store,
  pixelsPerMeter,
  theme,
  getSnapStep,
  onSelect,
  onCommitRect,
  onDragPreview,
}) {
  const ppm = pixelsPerMeter;
  const widthPx = fixture.width * ppm;
  const heightPx = fixture.height * ppm;
  const colors = getThemeColors(theme);
  const palette = getFixturePalette(fixture.fixture_type, colors);
  const isStorage = !isSolidFixture(fixture);

  const group = new window.Konva.Group({
    x: fixture.x * ppm,
    y: fixture.y * ppm,
    draggable: false,
    dragBoundFunc: (absPos) => {
      const parent = group.getParent();
      if (!parent || !store) {
        return absPos;
      }
      const parentTransform = parent.getAbsoluteTransform();
      const local = parentTransform.copy().invert().point(absPos);
      const step = getSnapStep();
      const curRect = group.getAttr("fixtureRect") || fixture;
      const candX = clamp(snapToGrid(local.x / ppm, step), 0, Math.max(0, store.width - curRect.width));
      const candY = clamp(snapToGrid(local.y / ppm, step), 0, Math.max(0, store.height - curRect.height));
      const nextRect = { x: candX, y: candY, width: curRect.width, height: curRect.height };
      const err = validateFixtureInStore({
        store,
        fixtureId: fixture.fixture_id,
        fixtureType: fixture.fixture_type,
        rect: nextRect,
        rotation: fixture.rotation,
      });
      group.setAttr("isLiveInvalid", Boolean(err));
      syncFixtureGroupStyle({ group, fixture, theme });
      onDragPreview({
        fixtureId: fixture.fixture_id,
        rect: nextRect,
        isValid: !err,
        error: err,
      });
      return parentTransform.point({ x: candX * ppm, y: candY * ppm });
    },
  });

  const bodyRect = new window.Konva.Rect({
    name: "fixture-body",
    x: 0,
    y: 0,
    width: widthPx,
    height: heightPx,
    fill: palette.fill,
    stroke: palette.stroke,
    strokeWidth: CANVAS_CONFIG.FIXTURE_STROKE_WIDTH_PX,
    cornerRadius: CANVAS_CONFIG.FIXTURE_CORNER_RADIUS_PX,
    dash: isStorage ? CANVAS_CONFIG.FIXTURE_DASH : [],
  });
  group.add(bodyRect);

  if (
    fixture.fixture_type === FIXTURE_TYPES.SWING_DOOR ||
    fixture.fixture_type === FIXTURE_TYPES.FIRE_EXIT
  ) {
    const clearance = getFixtureClearanceRect(fixture, store);
    addSwingArcNodes({ group, fixture, clearance, widthPx, heightPx, ppm, palette });
  } else if (fixture.fixture_type === FIXTURE_TYPES.SLIDING_DOOR) {
    addSlidingTrackNodes({ group, fixture, widthPx, heightPx, palette });
  } else if (fixture.fixture_type === FIXTURE_TYPES.CHECKOUT) {
    addCheckoutDetailNodes({ group, widthPx, heightPx, palette });
  }

  const displayText =
    fixture.label || FIXTURE_LABELS[fixture.fixture_type] || fixture.fixture_type;
  const labelNode = new window.Konva.Text({
    name: "fixture-label",
    x: 4,
    y: isStorage ? 4 : 0,
    width: Math.max(12, widthPx - 8),
    height: isStorage ? 18 : heightPx,
    text: displayText,
    fontSize: CANVAS_CONFIG.FIXTURE_FONT_SIZE_PX,
    fontStyle: "700",
    fill: fixture.fixture_type === FIXTURE_TYPES.FIRE_EXIT ? palette.stroke : colors.fixtureText,
    align: isStorage ? "left" : "center",
    verticalAlign: isStorage ? "top" : "middle",
    ellipsis: true,
    wrap: "none",
    listening: false,
  });
  group.add(labelNode);

  group.setAttr("fixtureId", fixture.fixture_id);
  group.setAttr("fixtureType", fixture.fixture_type);
  group.setAttr("fixtureRect", {
    x: fixture.x,
    y: fixture.y,
    width: fixture.width,
    height: fixture.height,
  });

  group.on("click tap", (evt) => {
    evt.cancelBubble = true;
    onSelect(fixture.fixture_id);
  });

  group.on("dragstart", () => {
    onSelect(fixture.fixture_id);
  });

  group.on("dragend", () => {
    onDragPreview(null);
    group.setAttr("isLiveInvalid", false);
    const prevRect = group.getAttr("fixtureRect");
    if (group.getAttr("suppressPinchCommit")) {
      group.setAttr("suppressPinchCommit", false);
      group.position({ x: prevRect.x * ppm, y: prevRect.y * ppm });
      syncFixtureGroupStyle({ group, fixture, theme });
      return;
    }
    const step = getSnapStep();
    const nextX = clamp(snapToGrid(group.x() / ppm, step), 0, Math.max(0, store.width - prevRect.width));
    const nextY = clamp(snapToGrid(group.y() / ppm, step), 0, Math.max(0, store.height - prevRect.height));
    const nextRect = { x: nextX, y: nextY, width: prevRect.width, height: prevRect.height };
    group.position({ x: nextRect.x * ppm, y: nextRect.y * ppm });
    syncFixtureGroupStyle({ group, fixture, theme });

    const unchanged =
      Math.abs(nextRect.x - prevRect.x) < FLOAT_TOLERANCE &&
      Math.abs(nextRect.y - prevRect.y) < FLOAT_TOLERANCE;
    if (!unchanged) {
      onCommitRect(fixture.fixture_id, nextRect, prevRect);
    }
  });

  group.on("transformend", () => {
    onDragPreview(null);
    group.setAttr("isLiveInvalid", false);
    const body = group.findOne(".fixture-body");
    const prevRect = group.getAttr("fixtureRect");
    if (group.getAttr("suppressPinchCommit")) {
      group.setAttr("suppressPinchCommit", false);
      group.scale({ x: 1, y: 1 });
      if (prevRect) {
        group.position({ x: prevRect.x * ppm, y: prevRect.y * ppm });
      }
      syncFixtureGroupStyle({ group, fixture, theme });
      return;
    }
    if (!body || !prevRect) {
      return;
    }
    const step = getSnapStep();
    const limits = RUNTIME_CONFIG.fixture_limits;
    const nextW = clamp(
      snapToGrid((body.width() * group.scaleX()) / ppm, step),
      limits.min_width_m,
      limits.max_width_m
    );
    const nextH = clamp(
      snapToGrid((body.height() * group.scaleY()) / ppm, step),
      limits.min_height_m,
      limits.max_height_m
    );
    const nextX = clamp(snapToGrid(group.x() / ppm, step), 0, Math.max(0, store.width - nextW));
    const nextY = clamp(snapToGrid(group.y() / ppm, step), 0, Math.max(0, store.height - nextH));
    group.scale({ x: 1, y: 1 });
    const nextRect = { x: nextX, y: nextY, width: nextW, height: nextH };
    const unchanged =
      Math.abs(nextRect.x - prevRect.x) < FLOAT_TOLERANCE &&
      Math.abs(nextRect.y - prevRect.y) < FLOAT_TOLERANCE &&
      Math.abs(nextRect.width - prevRect.width) < FLOAT_TOLERANCE &&
      Math.abs(nextRect.height - prevRect.height) < FLOAT_TOLERANCE;
    if (!unchanged) {
      onCommitRect(fixture.fixture_id, nextRect, prevRect);
    }
  });

  return group;
}

/** Synchronize fixture border, fill, and selection styling. */
export function syncFixtureGroupStyle({ group, fixture, theme, isSelected = false, isSaving = false }) {
  const body = group.findOne(".fixture-body");
  if (!body) {
    return;
  }
  const colors = getThemeColors(theme);
  const palette = getFixturePalette(fixture.fixture_type, colors);
  const isInvalid = Boolean(group.getAttr("isLiveInvalid"));

  if (isInvalid) {
    body.fill(colors.invalidFill);
    body.stroke(colors.invalidStroke);
    body.strokeWidth(CANVAS_CONFIG.FIXTURE_SELECTED_STROKE_WIDTH_PX);
    body.dash(CANVAS_CONFIG.INVALID_DASH);
    return;
  }

  body.fill(isSaving ? colors.shelfSavingFill : palette.fill);
  body.stroke(isSelected ? colors.fixtureSelectedStroke : palette.stroke);
  body.strokeWidth(
    isSelected ? CANVAS_CONFIG.FIXTURE_SELECTED_STROKE_WIDTH_PX : CANVAS_CONFIG.FIXTURE_STROKE_WIDTH_PX
  );
  body.dash(!isSolidFixture(fixture) ? CANVAS_CONFIG.FIXTURE_DASH : []);
}