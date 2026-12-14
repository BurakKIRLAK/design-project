/** Pure geometry helpers for multi-select alignment, auto-layout, and aisle dimensions. */

import { CANVAS_CONFIG, FLOAT_TOLERANCE, RUNTIME_CONFIG } from "./constants.js";
import {
  checkFixtureConflict,
  clamp,
  getFixtureClearanceRect,
  isSolidFixture,
  rectsOverlap,
  snapToGrid,
  validateAisleGaps,
} from "./helpers.js";

function collectObstacles(store) {
  const obstacles = [];
  for (const fixture of store?.fixtures || []) {
    if (isSolidFixture(fixture)) {
      obstacles.push({ x: fixture.x, y: fixture.y, width: fixture.width, height: fixture.height });
    }
    const clearance = getFixtureClearanceRect(fixture, store);
    if (clearance) {
      obstacles.push(clearance);
    }
  }
  return obstacles;
}

function validateBatchCandidates(store, candidatesByNum) {
  const allRects = new Map();
  for (const shelf of store.shelves || []) {
    allRects.set(
      shelf.shelf_number,
      candidatesByNum.get(shelf.shelf_number) || {
        x: shelf.x,
        y: shelf.y,
        width: shelf.width,
        height: shelf.height,
      }
    );
  }

  for (const [shelfNum, rect] of allRects.entries()) {
    if (
      rect.x < -FLOAT_TOLERANCE ||
      rect.y < -FLOAT_TOLERANCE ||
      rect.x + rect.width > store.width + FLOAT_TOLERANCE ||
      rect.y + rect.height > store.height + FLOAT_TOLERANCE
    ) {
      return `Shelf #${shelfNum} would exceed store boundaries (${store.width}m × ${store.height}m).`;
    }
    for (const [otherNum, otherRect] of allRects.entries()) {
      if (otherNum !== shelfNum && rectsOverlap(rect, otherRect)) {
        return `Shelf #${shelfNum} would overlap Shelf #${otherNum}.`;
      }
    }
    for (const fixture of store.fixtures || []) {
      const conflict = checkFixtureConflict(fixture, rect, store);
      if (conflict.blocked) {
        return `Shelf #${shelfNum}: ${conflict.error}`;
      }
    }
  }
  return null;
}

/** Compute validated batch layout updates for selected shelves. */
export function computeAlignmentBatch(store, selectedNumbers, mode) {
  if (!store) {
    return { ok: false, error: "Select a supermarket first." };
  }
  const selected = (store.shelves || []).filter((s) => selectedNumbers.includes(s.shelf_number));
  if (selected.length < 2) {
    return { ok: false, error: "Select at least 2 shelves to align." };
  }

  const step = Math.max(
    CANVAS_CONFIG.MIN_GRID_STEP_M,
    RUNTIME_CONFIG.grid_snap_step_m || CANVAS_CONFIG.MIN_GRID_STEP_M
  );
  const candidates = new Map();

  if (mode === "align-top") {
    const minY = Math.min(...selected.map((s) => s.y));
    for (const s of selected) {
      candidates.set(s.shelf_number, { x: s.x, y: minY, width: s.width, height: s.height });
    }
  } else if (mode === "align-bottom") {
    const maxBottom = Math.max(...selected.map((s) => s.y + s.height));
    for (const s of selected) {
      candidates.set(s.shelf_number, {
        x: s.x,
        y: snapToGrid(maxBottom - s.height, step),
        width: s.width,
        height: s.height,
      });
    }
  } else if (mode === "align-left") {
    const minX = Math.min(...selected.map((s) => s.x));
    for (const s of selected) {
      candidates.set(s.shelf_number, { x: minX, y: s.y, width: s.width, height: s.height });
    }
  } else if (mode === "align-center-y") {
    const minY = Math.min(...selected.map((s) => s.y));
    const maxBottom = Math.max(...selected.map((s) => s.y + s.height));
    const midY = (minY + maxBottom) / 2;
    for (const s of selected) {
      candidates.set(s.shelf_number, {
        x: s.x,
        y: snapToGrid(midY - s.height / 2, step),
        width: s.width,
        height: s.height,
      });
    }
  } else if (mode === "equalize-h" || mode === "equalize-v") {
    if (selected.length < 3) {
      return { ok: false, error: "Select at least 3 shelves to equalize gaps." };
    }
    const isH = mode === "equalize-h";
    const sorted = [...selected].sort((a, b) => (isH ? a.x - b.x : a.y - b.y));
    const first = sorted[0];
    const last = sorted[sorted.length - 1];
    const totalShelfSpan = sorted.reduce((acc, s) => acc + (isH ? s.width : s.height), 0);
    const totalSpan = (isH ? last.x + last.width - first.x : last.y + last.height - first.y);
    const avgGap = (totalSpan - totalShelfSpan) / (sorted.length - 1);
    if (avgGap < -FLOAT_TOLERANCE) {
      return { ok: false, error: "Selected shelves do not have enough span to equalize gaps." };
    }
    let cursor = isH ? first.x : first.y;
    for (let idx = 0; idx < sorted.length; idx += 1) {
      const s = sorted[idx];
      const nextPos = idx === sorted.length - 1 ? (isH ? last.x : last.y) : snapToGrid(cursor, step);
      candidates.set(s.shelf_number, {
        x: isH ? nextPos : s.x,
        y: isH ? s.y : nextPos,
        width: s.width,
        height: s.height,
      });
      cursor = nextPos + (isH ? s.width : s.height) + Math.max(0, avgGap);
    }
  } else {
    return { ok: false, error: "Unsupported alignment action." };
  }

  const err = validateBatchCandidates(store, candidates);
  if (err) {
    return { ok: false, error: err };
  }

  return {
    ok: true,
    items: Array.from(candidates.entries()).map(([shelf_number, rect]) => ({
      shelf_number,
      rect,
    })),
  };
}

function tryPackCorridors(shelves, store, obstacles, gapM, step) {
  const placed = new Map();
  let colX = snapToGrid(0.5, step);
  if (colX + shelves[0].width > store.width + FLOAT_TOLERANCE) {
    colX = 0;
  }

  let index = 0;
  let prevColRight = null;

  while (index < shelves.length) {
    if (prevColRight !== null) {
      colX = snapToGrid(prevColRight + gapM, step);
    }

    let colWidth = 0;
    let cursorY = snapToGrid(0.5, step);
    if (cursorY + shelves[index].height > store.height + FLOAT_TOLERANCE) {
      cursorY = 0;
    }

    let placedInCol = 0;
    while (index < shelves.length) {
      const shelf = shelves[index];
      if (colX + shelf.width > store.width + FLOAT_TOLERANCE) {
        return null;
      }

      let foundY = null;
      for (
        let candY = cursorY;
        candY + shelf.height <= store.height + FLOAT_TOLERANCE;
        candY = snapToGrid(candY + step, step)
      ) {
        const candRect = { x: colX, y: candY, width: shelf.width, height: shelf.height };
        const hitsObstacle = obstacles.some((obs) => rectsOverlap(candRect, obs));
        if (!hitsObstacle) {
          foundY = candY;
          break;
        }
      }

      if (foundY === null) {
        if (placedInCol === 0) {
          // Shift column right if blocked across entire height; verify gap stays within bounds.
          colX = snapToGrid(colX + step, step);
          if (colX + shelf.width > store.width + FLOAT_TOLERANCE) {
            return null;
          }
          if (prevColRight !== null && colX - prevColRight > gapM + FLOAT_TOLERANCE) {
            return null;
          }
          continue;
        }
        break;
      }

      placed.set(shelf.shelf_number, {
        x: colX,
        y: foundY,
        width: shelf.width,
        height: shelf.height,
      });
      colWidth = Math.max(colWidth, shelf.width);
      cursorY = snapToGrid(foundY + shelf.height + gapM, step);
      placedInCol += 1;
      index += 1;
    }

    if (placedInCol === 0) {
      return null;
    }
    prevColRight = colX + colWidth;
  }

  return placed;
}

/** Arrange store shelves into obstacle-free corridors within aisle gaps. */
export function computeAutoLayoutBatch(store, minGapM, maxGapM) {
  if (!store) {
    return { ok: false, error: "Select a supermarket first." };
  }
  const shelves = [...(store.shelves || [])].sort((a, b) => a.shelf_number - b.shelf_number);
  if (shelves.length === 0) {
    return { ok: false, error: "Add at least one shelf before running Auto-Layout." };
  }

  const gapErr = validateAisleGaps(minGapM, maxGapM);
  if (gapErr) {
    return { ok: false, error: gapErr };
  }

  const minG = Number(minGapM);
  const maxG = Number(maxGapM);
  const step = Math.max(
    CANVAS_CONFIG.MIN_GRID_STEP_M,
    RUNTIME_CONFIG.grid_snap_step_m || CANVAS_CONFIG.MIN_GRID_STEP_M
  );
  const preferred = snapToGrid(
    clamp(RUNTIME_CONFIG.aisle_limits.default_gap_m, minG, maxG),
    step
  );
  const candidateGaps = [preferred];
  for (let g = snapToGrid(minG, step); g <= maxG + FLOAT_TOLERANCE; g = snapToGrid(g + step, step)) {
    if (g >= minG - FLOAT_TOLERANCE && !candidateGaps.includes(g)) {
      candidateGaps.push(g);
    }
  }

  const obstacles = collectObstacles(store);
  for (const gap of candidateGaps) {
    const packed = tryPackCorridors(shelves, store, obstacles, gap, step);
    if (!packed) {
      continue;
    }
    const err = validateBatchCandidates(store, packed);
    if (!err) {
      return {
        ok: true,
        gapUsed: gap,
        items: shelves.map((s) => ({
          shelf_number: s.shelf_number,
          rect: packed.get(s.shelf_number),
        })),
      };
    }
  }

  return {
    ok: false,
    error: `Cannot arrange all shelves with aisle gaps between ${minG}m and ${maxG}m while avoiding solid fixtures and store bounds. Try a smaller min gap or wider store.`,
  };
}

/** Compute horizontal and vertical aisle gap segments between adjacent shelves. */
export function computeAisleDimensions(store, selectedNumbers = []) {
  const shelves = store?.shelves || [];
  if (shelves.length < 2) {
    return [];
  }
  const filterSet = selectedNumbers.length > 0 ? new Set(selectedNumbers) : null;
  const segments = [];
  const seenKeys = new Set();

  for (const a of shelves) {
    let bestRight = null;
    let bestDown = null;

    for (const b of shelves) {
      if (a.shelf_number === b.shelf_number) {
        continue;
      }
      if (filterSet && !filterSet.has(a.shelf_number) && !filterSet.has(b.shelf_number)) {
        continue;
      }

      const overlapYStart = Math.max(a.y, b.y);
      const overlapYEnd = Math.min(a.y + a.height, b.y + b.height);
      if (overlapYEnd - overlapYStart > FLOAT_TOLERANCE && b.x >= a.x + a.width - FLOAT_TOLERANCE) {
        const gapX = b.x - (a.x + a.width);
        if (gapX >= CANVAS_CONFIG.DIM_MIN_GAP_M && (!bestRight || gapX < bestRight.meters)) {
          const midY = (overlapYStart + overlapYEnd) / 2;
          bestRight = {
            x1: a.x + a.width,
            y1: midY,
            x2: b.x,
            y2: midY,
            meters: Math.round(gapX * 100) / 100,
          };
        }
      }

      const overlapXStart = Math.max(a.x, b.x);
      const overlapXEnd = Math.min(a.x + a.width, b.x + b.width);
      if (overlapXEnd - overlapXStart > FLOAT_TOLERANCE && b.y >= a.y + a.height - FLOAT_TOLERANCE) {
        const gapY = b.y - (a.y + a.height);
        if (gapY >= CANVAS_CONFIG.DIM_MIN_GAP_M && (!bestDown || gapY < bestDown.meters)) {
          const midX = (overlapXStart + overlapXEnd) / 2;
          bestDown = {
            x1: midX,
            y1: a.y + a.height,
            x2: midX,
            y2: b.y,
            meters: Math.round(gapY * 100) / 100,
          };
        }
      }
    }

    for (const seg of [bestRight, bestDown]) {
      if (!seg) {
        continue;
      }
      const key = `${seg.x1.toFixed(2)}:${seg.y1.toFixed(2)}:${seg.x2.toFixed(2)}:${seg.y2.toFixed(2)}`;
      if (!seenKeys.has(key)) {
        seenKeys.add(key);
        segments.push(seg);
      }
    }
  }
  return segments;
}