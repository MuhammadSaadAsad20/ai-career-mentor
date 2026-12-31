/**
 * Mixes the lights of the room in the browser.
 *
 * web/art/room.py renders the room once for each light, in grey. Light adds up, so any mood of the
 * room is the sum of those pictures, each one coloured and as bright as we like. That is what the
 * shader does, which gives rendered quality at the cost of drawing one rectangle.
 */

import depthHall from "./depth-hall.webp";
import depthRoom from "./depth-room.webp";
import depthSeat from "./depth-seat.webp";
import lightsHall from "./lights-hall.webp";
import lightsRoom from "./lights-room.webp";
import lightsSeat from "./lights-seat.webp";

/** The colour of each ring, from the outside in. Question 1 is the outer ring. */
export const RINGS = ["#1a3cf5", "#b3123f", "#f23a1a", "#ff8a24", "#ffdcae"] as const;
const LAMP = "#c9d4ff";

export type View = "room" | "hall" | "seat";

/** `focus` is the part that stays visible when the picture is cropped, as in object-position. */
const VIEWS: Record<View, { lights: string; depth: string; ratio: number; focus: [number, number]; grid: [number, number] }> = {
  room: { lights: lightsRoom, depth: depthRoom, ratio: 16 / 9, focus: [0.8, 0.34], grid: [2, 3] },
  hall: { lights: lightsHall, depth: depthHall, ratio: 10 / 16, focus: [0.5, 0.5], grid: [3, 2] },
  seat: { lights: lightsSeat, depth: depthSeat, ratio: 4 / 5, focus: [0.42, 0.35], grid: [3, 2] },
};

/** How bright a score makes its ring. A weak answer stays clearly dimmer than a strong one. */
export const levelFor = (score: number | null | undefined): number =>
  score === null || score === undefined ? 0 : 0.12 + 1.13 * (score / 10) ** 2;

const VERTEX = `#version 300 es
void main() { gl_Position = vec4(gl_VertexID == 1 ? 3 : -1, gl_VertexID == 2 ? 3 : -1, 0, 1); }`;

// BRIGHTEST and EXPOSURE match web/art/pack.py.
const FRAGMENT = `#version 300 es
precision highp float;
uniform sampler2D lights, depth;
uniform vec2 size, focus, look, grid;
uniform float ratio, level[6];
uniform vec3 tint[6];
out vec4 colour;
const float BRIGHTEST = 1.6, EXPOSURE = 1.3;

float light(int number, vec2 at) {
  vec2 edge = grid / vec2(textureSize(lights, 0));
  int across = int(grid.x);
  float stored = texture(lights, (clamp(at, edge, 1.0 - edge) + vec2(number % across, number / across)) / grid).r;
  return stored * stored * BRIGHTEST;
}
float noise(vec2 at) { return fract(sin(dot(at, vec2(12.9898, 78.233))) * 43758.5453); }

void main() {
  vec2 at = vec2(gl_FragCoord.x, size.y - gl_FragCoord.y) / size;
  float shape = size.x / size.y;
  vec2 part = shape > ratio ? vec2(1, ratio / shape) : vec2(shape / ratio, 1);
  at = focus * (1.0 - part) + at * part;
  at = mix(vec2(0.5), at, 0.965);
  // Near things move more than far ones when the viewer does.
  at += look * (0.45 - texture(depth, at).r) * 0.022;

  vec3 sum = vec3(0);
  for (int i = 0; i < 6; i++) sum += light(i, at) * level[i] * tint[i];
  sum *= EXPOSURE;
  sum = clamp(sum * (2.51 * sum + 0.03) / (sum * (2.43 * sum + 0.59) + 0.14), 0.0, 1.0);
  sum = mix(sum * 12.92, 1.055 * pow(sum, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, sum));
  // Fine grain, which also hides the steps between dark shades.
  colour = vec4(sum + (noise(gl_FragCoord.xy) - 0.5) * 0.016, 1);
}`;

function linear(colour: string): number[] {
  return [1, 3, 5].map((start) => {
    const c = parseInt(colour.slice(start, start + 2), 16) / 255;
    return c < 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
}

async function load(url: string): Promise<HTMLImageElement> {
  const image = new Image();
  image.src = url;
  await image.decode();
  return image;
}

export interface Lights {
  /** Brightness of the five rings, and the ring that is waiting for an answer. */
  set(levels: readonly number[], waiting: number | null): void;
  stop(): void;
}

/** Null if this browser cannot draw it. `onFail` is for problems that show up later. */
export function openRoom(canvas: HTMLCanvasElement, fixedView: View | null, onFail: () => void): Lights | null {
  const gl = canvas.getContext("webgl2", { alpha: false, antialias: false, powerPreference: "low-power" });
  if (!gl) return null;
  const program = gl.createProgram();
  for (const [type, source] of [
    [gl.VERTEX_SHADER, VERTEX],
    [gl.FRAGMENT_SHADER, FRAGMENT],
  ] as const) {
    const shader = gl.createShader(type)!;
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    gl.attachShader(program, shader);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return null;
  gl.useProgram(program);
  const at = (name: string) => gl.getUniformLocation(program, name);
  const places = { size: at("size"), look: at("look"), level: at("level"), focus: at("focus"), ratio: at("ratio"), grid: at("grid") };
  gl.uniform1i(at("lights"), 0);
  gl.uniform1i(at("depth"), 1);
  gl.uniform3fv(at("tint"), [...RINGS, LAMP].flatMap(linear));

  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  const now = [0, 0, 0, 0, 0, 0];
  const flare = [0, 0, 0, 0, 0]; // Extra light that fades, for a ring that just got its score.
  let goal: readonly number[] = [0, 0, 0, 0, 0];
  let waiting: number | null = null;
  let waitingSince = 0;
  let look = [0, 0];
  let lookGoal = [0, 0];
  let view: View | null = null;
  let readyAt = 0; // When the pictures arrived. Zero until then.
  let last = 0;
  let frame = 0;
  let visible = true;
  let stopped = false;
  const textures: WebGLTexture[] = [];

  function draw(time: number) {
    frame = 0;
    if (stopped || !readyAt || !visible) return;
    const passed = Math.min(0.05, (time - last) / 1000);
    last = time;
    let moving = false;
    // The lamp shows the shape of a dark room, and would wash out the colours of a lit one.
    const lamp = 0.85 - 0.09 * goal.reduce((sum, level) => sum + Math.min(level, 1), 0);
    for (let i = 0; i < 6; i++) {
      let target = i === 5 ? lamp : (goal[i] ?? 0) + flare[i]!;
      if (flare[i]) {
        flare[i] = flare[i]! < 0.01 ? 0 : flare[i]! * Math.exp(-passed * 1.3);
        moving = true;
      }
      if (i === waiting) {
        // It breathes for a minute and then rests, so that a long answer does not drain a battery.
        const breathes = !calm.matches && time - waitingSince < 60_000;
        moving ||= breathes;
        target = Math.max(target, breathes ? 0.34 + 0.16 * Math.sin(time / 620) : 0.4);
      }
      // The first time, the rings come on one after the other.
      if (!calm.matches && time - readyAt < 250 + i * 240 && i < 5) {
        moving = true;
        continue;
      }
      now[i]! += (target - now[i]!) * (calm.matches ? 1 : 1 - Math.exp(-passed * 3.2));
      if (Math.abs(target - now[i]!) > 0.002) moving = true;
    }
    look = look.map((value, i) => value + (lookGoal[i]! - value) * (1 - Math.exp(-passed * 4)));
    if (Math.abs(look[0]! - lookGoal[0]!) + Math.abs(look[1]! - lookGoal[1]!) > 0.004) moving = true;
    gl!.uniform1fv(places.level, now);
    gl!.uniform2f(places.look, look[0]!, look[1]!);
    gl!.uniform2f(places.size, canvas.width, canvas.height);
    gl!.drawArrays(gl!.TRIANGLES, 0, 3);
    // Draw only while something changes, so that a still room costs nothing.
    if (moving) frame = requestAnimationFrame(draw);
  }
  function wake() {
    if (frame || stopped) return;
    last = performance.now();
    frame = requestAnimationFrame(draw);
  }

  function texture(slot: number, image: HTMLImageElement) {
    gl!.activeTexture(gl!.TEXTURE0 + slot);
    gl!.deleteTexture(textures[slot] ?? null);
    textures[slot] = gl!.createTexture();
    gl!.bindTexture(gl!.TEXTURE_2D, textures[slot]);
    gl!.pixelStorei(gl!.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl!.NONE);
    gl!.pixelStorei(gl!.UNPACK_ALIGNMENT, 1);
    gl!.texImage2D(gl!.TEXTURE_2D, 0, gl!.R8, gl!.RED, gl!.UNSIGNED_BYTE, image);
    gl!.generateMipmap(gl!.TEXTURE_2D);
    gl!.texParameteri(gl!.TEXTURE_2D, gl!.TEXTURE_MIN_FILTER, gl!.LINEAR_MIPMAP_LINEAR);
    for (const side of [gl!.TEXTURE_WRAP_S, gl!.TEXTURE_WRAP_T]) {
      gl!.texParameteri(gl!.TEXTURE_2D, side, gl!.CLAMP_TO_EDGE);
    }
  }

  async function show(wanted: View) {
    if (view === wanted) return;
    view = wanted;
    const { lights, depth, ratio, focus, grid } = VIEWS[wanted];
    try {
      const pictures = await Promise.all([load(lights), load(depth)]);
      if (stopped || view !== wanted) return; // Resized again meanwhile.
      pictures.forEach((picture, slot) => texture(slot, picture));
    } catch {
      if (!stopped) onFail();
      return;
    }
    gl!.uniform1f(places.ratio, ratio);
    gl!.uniform2f(places.focus, ...focus);
    gl!.uniform2f(places.grid, ...grid);
    readyAt ||= performance.now();
    wake();
  }

  const resized = new ResizeObserver(() => {
    const { clientWidth: width, clientHeight: height } = canvas;
    if (!width || !height) return;
    // Never more than about 2.4 million pixels, to stay smooth on large and dense screens.
    const scale = Math.min(devicePixelRatio, 2, Math.sqrt(2_400_000 / (width * height)));
    canvas.width = Math.round(width * scale);
    canvas.height = Math.round(height * scale);
    gl.viewport(0, 0, canvas.width, canvas.height);
    void show(fixedView ?? (width / height < 0.9 ? "hall" : "room"));
    if (readyAt) {
      cancelAnimationFrame(frame);
      last = performance.now();
      draw(last); // At once, because changing the size cleared the canvas.
    }
  });
  resized.observe(canvas);
  const seen = new IntersectionObserver(([entry]) => {
    visible = entry?.isIntersecting ?? true;
    if (visible) wake();
  });
  seen.observe(canvas);

  const point = (event: PointerEvent) => {
    if (event.pointerType !== "mouse" || calm.matches || !visible) return;
    lookGoal = [(event.clientX / innerWidth) * 2 - 1, (event.clientY / innerHeight) * 2 - 1];
    wake();
  };
  const lost = () => onFail();
  addEventListener("pointermove", point, { passive: true });
  canvas.addEventListener("webglcontextlost", lost);

  return {
    set(levels, ring) {
      if (readyAt && !calm.matches) {
        levels.forEach((level, i) => {
          if (level && !goal[i]) flare[i] = 1.6;
        });
      }
      goal = levels;
      if (ring !== waiting) waitingSince = performance.now();
      waiting = ring;
      wake();
    },
    stop() {
      stopped = true;
      cancelAnimationFrame(frame);
      resized.disconnect();
      seen.disconnect();
      removeEventListener("pointermove", point);
      canvas.removeEventListener("webglcontextlost", lost);
      textures.forEach((item) => gl.deleteTexture(item));
      gl.deleteProgram(program);
    },
  };
}
