// A small 3D projection, enough to draw the network layers without a 3D library.
// A point is [x, y, z]; y points up. The view turns by `yaw` around y, then tilts by `pitch`
// around x, then a perspective divide makes far things smaller.

/** Turn and tilt the point, then project it onto the screen: `{ x, y, depth }`. */
export function project([x, y, z], { yaw, pitch, scale, distance, width, height }) {
  const cosYaw = Math.cos(yaw), sinYaw = Math.sin(yaw);
  const x1 = x * cosYaw - z * sinYaw;
  const z1 = x * sinYaw + z * cosYaw;
  const cosPitch = Math.cos(pitch), sinPitch = Math.sin(pitch);
  const y2 = y * cosPitch - z1 * sinPitch;
  const z2 = y * sinPitch + z1 * cosPitch;
  const perspective = distance / (distance + z2);
  return { x: width / 2 + x1 * scale * perspective, y: height / 2 - y2 * scale * perspective, depth: z2 };
}

/** Where node `index` of `count` stands: four columns, centred on the origin. */
export function nodePosition(index, count, spacing = 2) {
  const columns = 4, rows = Math.ceil(count / columns);
  const column = index % columns, row = Math.floor(index / columns);
  return [(column - (Math.min(count, columns) - 1) / 2) * spacing, 0, (row - (rows - 1) / 2) * spacing];
}
