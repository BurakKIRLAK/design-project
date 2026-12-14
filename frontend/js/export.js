/** Client-side Konva PNG composition with store header and symbol legend. */

import { CANVAS_CONFIG, RUNTIME_CONFIG, getThemeColors } from "./constants.js";

function loadImage(dataUrl) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error("Failed to render exported floor image."));
    img.src = dataUrl;
  });
}

function drawLegendSwatch(ctx, x, y, fill, stroke, label, textColor, isDashed = false) {
  const box = 12;
  ctx.save();
  ctx.fillStyle = fill;
  ctx.strokeStyle = stroke;
  ctx.lineWidth = 1.5;
  if (isDashed) {
    ctx.setLineDash([3, 2]);
  }
  ctx.fillRect(x, y, box, box);
  ctx.strokeRect(x, y, box, box);
  ctx.restore();

  ctx.fillStyle = textColor;
  ctx.font = "600 11px -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif";
  ctx.textBaseline = "middle";
  ctx.fillText(label, x + box + 6, y + box / 2);
}

/** Export Konva floor map with automatic store header and symbol legend. */
export async function composeStoreExportPng({ mapCanvas, store, theme, includeDimensions }) {
  if (!mapCanvas || !store) {
    throw new Error("Select a supermarket before exporting.");
  }

  const stageDataUrl = await mapCanvas.exportFloorDataUrl({ includeDimensions });
  const stageImg = await loadImage(stageDataUrl);
  const colors = getThemeColors(theme);
  const ratio = CANVAS_CONFIG.EXPORT_PIXEL_RATIO;
  const pad = CANVAS_CONFIG.EXPORT_PADDING_PX;
  const headerH = CANVAS_CONFIG.EXPORT_HEADER_H_PX;
  const legendH = CANVAS_CONFIG.EXPORT_LEGEND_H_PX;

  const mapDrawW = stageImg.width / ratio;
  const mapDrawH = stageImg.height / ratio;
  const totalW = Math.max(720, mapDrawW + pad * 2);
  const totalH = headerH + mapDrawH + legendH + pad * 2;

  const outCanvas = document.createElement("canvas");
  outCanvas.width = Math.round(totalW * ratio);
  outCanvas.height = Math.round(totalH * ratio);
  const ctx = outCanvas.getContext("2d");
  if (!ctx) {
    throw new Error("2D canvas export is not supported in this browser.");
  }

  ctx.scale(ratio, ratio);
  ctx.fillStyle = colors.gridBg;
  ctx.fillRect(0, 0, totalW, totalH);

  // Store Header Strip
  ctx.fillStyle = colors.exportHeaderBg;
  ctx.fillRect(0, 0, totalW, headerH);
  ctx.strokeStyle = colors.exportBorder;
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(0, headerH);
  ctx.lineTo(totalW, headerH);
  ctx.stroke();

  ctx.fillStyle = colors.exportHeaderText;
  ctx.font = "700 17px -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif";
  ctx.textBaseline = "middle";
  ctx.fillText(`${store.name} — ${store.location}`, pad, headerH * 0.38);

  const shelfCount = (store.shelves || []).length;
  const fixtureCount = (store.fixtures || []).length;
  const productCount = (store.shelves || []).reduce(
    (sum, item) => sum + (item.products || []).length,
    0
  );
  const unit = RUNTIME_CONFIG.coordinate_unit;
  ctx.fillStyle = colors.exportHeaderSubText;
  ctx.font = "600 12px -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif";
  ctx.fillText(
    `${store.width}${unit} × ${store.height}${unit} · ${shelfCount} shelves · ${fixtureCount} fixtures · ${productCount} items`,
    pad,
    headerH * 0.72
  );

  // Floor Map Image
  const mapX = (totalW - mapDrawW) / 2;
  const mapY = headerH + pad;
  ctx.drawImage(stageImg, mapX, mapY, mapDrawW, mapDrawH);

  // Symbol Legend Strip
  const legendY = headerH + mapDrawH + pad * 2;
  ctx.fillStyle = colors.exportHeaderBg;
  ctx.fillRect(0, legendY, totalW, legendH);
  ctx.strokeStyle = colors.exportBorder;
  ctx.beginPath();
  ctx.moveTo(0, legendY);
  ctx.lineTo(totalW, legendY);
  ctx.stroke();

  const row1Y = legendY + 14;
  const row2Y = legendY + 38;
  const colStep = Math.max(130, (totalW - pad * 2) / 5);

  drawLegendSwatch(ctx, pad, row1Y, colors.shelfFill, colors.shelfStroke, "Shelf (OK)", colors.exportHeaderText);
  drawLegendSwatch(ctx, pad + colStep, row1Y, colors.shelfWarningFill, colors.shelfWarningStroke, "Expiring Soon", colors.exportHeaderText);
  drawLegendSwatch(ctx, pad + colStep * 2, row1Y, colors.shelfExpiredFill, colors.shelfExpiredStroke, "Expired Alert", colors.exportHeaderText);
  drawLegendSwatch(ctx, pad + colStep * 3, row1Y, colors.frontEdgeStripe, colors.frontEdgeStripe, "Front / Aisle Edge", colors.exportHeaderText);

  drawLegendSwatch(ctx, pad, row2Y, colors.fixtureDoorFill, colors.fixtureDoorStroke, "Door / Track", colors.exportHeaderText);
  drawLegendSwatch(ctx, pad + colStep, row2Y, colors.fixtureFireFill, colors.fixtureFireStroke, "Fire Exit", colors.exportHeaderText);
  drawLegendSwatch(ctx, pad + colStep * 2, row2Y, colors.fixtureCheckoutFill, colors.fixtureCheckoutStroke, "Checkout", colors.exportHeaderText);
  drawLegendSwatch(ctx, pad + colStep * 3, row2Y, colors.fixtureStorageFill, colors.fixtureStorageStroke, "Storage Zone", colors.exportHeaderText, true);

  return outCanvas.toDataURL("image/png");
}