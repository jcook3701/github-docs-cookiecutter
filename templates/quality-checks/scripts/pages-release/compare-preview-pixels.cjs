// SPDX-License-Identifier: GPL-3.0-or-later
"use strict";

// Decode screenshot pixels in an isolated about:blank browser page.
// Permit one-value renderer rounding on at most 0.01% of image pixels.
// Any dimension change, larger channel difference, or more changed pixels fails.
async function comparePixels(page, left, right) {
  return page.evaluate(async ([a, b]) => {
    async function decode(encoded) {
      const response = await fetch("data:image/png;base64," + encoded);
      const bitmap = await createImageBitmap(await response.blob());
      const canvas = document.createElement("canvas");
      canvas.width = bitmap.width;
      canvas.height = bitmap.height;
      const ctx = canvas.getContext("2d", { willReadFrequently: true });
      ctx.drawImage(bitmap, 0, 0);
      bitmap.close();
      return { width: canvas.width, height: canvas.height,
        data: ctx.getImageData(0, 0, canvas.width, canvas.height).data };
    }
    const x = await decode(a);
    const y = await decode(b);
    if (x.width !== y.width || x.height !== y.height) {
      return { matches: false, dimensions: [[x.width, x.height], [y.width, y.height]] };
    }
    let changed = 0;
    let maximumDelta = 0;
    for (let i = 0; i < x.data.length; i += 4) {
      let delta = 0;
      for (let channel = 0; channel < 4; channel++) {
        delta = Math.max(delta, Math.abs(x.data[i + channel] - y.data[i + channel]));
      }
      if (delta > 0) changed++;
      maximumDelta = Math.max(maximumDelta, delta);
    }
    const roundingBudget = Math.floor(x.width * x.height / 10000);
    return { matches: changed <= roundingBudget && maximumDelta <= 1,
      width: x.width, height: x.height, changed, maximumDelta, roundingBudget };
  }, [left.toString("base64"), right.toString("base64")]);
}
module.exports = { comparePixels };
