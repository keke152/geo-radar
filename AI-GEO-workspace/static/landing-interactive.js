/* Local NASA Blue Marble globe with the original six platform orbits. */
(() => {
 const visual = document.querySelector('.landing-globe');
 const canvas = document.querySelector('#geo-earth');
 if (!visual || !canvas) return;

 const assets = new URL('.', document.currentScript.src);
 const initialView = {longitude: 1.76, latitude: .34};
 const interactionLabel = '可拖动地球或用方向键旋转，按 Home 恢复初始视角。';
 const vertexSource = `#version 300 es
  in vec2 position;
  out vec2 screenPosition;
  void main() {
   screenPosition = position;
   gl_Position = vec4(position, 0.0, 1.0);
  }`;

 const fragmentSource = `#version 300 es
  precision highp float;
  in vec2 screenPosition;
  out vec4 pixel;
  uniform vec2 sphereScale;
  uniform float sphereCenterY;
  uniform vec2 rotation;
  uniform sampler2D surface;
  uniform sampler2D clouds;

  const float pi = 3.14159265359;
  const vec3 sunlight = vec3(-0.49, 0.48, 0.727);

  vec3 displayColor(vec3 linearColor) {
   return mix(12.92 * linearColor, 1.055 * pow(linearColor, vec3(1.0 / 2.4)) - 0.055,
    step(vec3(0.0031308), linearColor));
  }

  vec2 repeatLongitudeGradient(vec2 gradient) {
   return vec2(gradient.x - floor(gradient.x + 0.5), gradient.y);
  }

  void main() {
   vec2 p = (screenPosition - vec2(0.0, sphereCenterY)) / sphereScale;
   float radius = length(p);
   float edge = max(fwidth(radius), 0.001);
   float disc = 1.0 - smoothstep(1.0 - edge, 1.0 + edge, radius);
   float halo = 0.31 * exp(-max(0.0, radius - 1.0) * 43.0);
   halo *= 0.42 + 0.58 * smoothstep(-0.55, 0.75, dot(p, sunlight.xy));
   vec3 normal = vec3(p, sqrt(max(0.0, 1.0 - dot(p, p))));
   float cosLatitude = cos(rotation.y);
   float sinLatitude = sin(rotation.y);
   float lat = asin(clamp(normal.y * cosLatitude + normal.z * sinLatitude, -1.0, 1.0));
   float lon = atan(normal.x, normal.z * cosLatitude - normal.y * sinLatitude) + rotation.x;
   vec2 uv = vec2(lon / (2.0 * pi) + 0.5, 0.5 - lat / pi);
   // atan jumps one texture period at its branch. Wrap the sampling gradients
   // before choosing a mip level, and evaluate them on both sides of the limb.
   vec2 uvDx = repeatLongitudeGradient(dFdx(uv));
   vec2 uvDy = repeatLongitudeGradient(dFdy(uv));
   if (radius > 1.0 + edge) {
    pixel = vec4(0.29, 0.56, 0.92, halo);
    return;
   }

   float diffuse = max(0.0, dot(normal, sunlight));
   float light = 0.37 + 0.72 * diffuse;
   vec3 ground = textureGrad(surface, uv, uvDx, uvDy).rgb;
   float cloud = pow(textureGrad(clouds, uv, uvDx, uvDy).r, 1.45) * 0.48;
   vec3 color = mix(ground, vec3(0.83, 0.90, 1.0), cloud) * light;
   float limb = pow(1.0 - normal.z, 3.5) * (0.24 + 0.76 * diffuse);
   color += vec3(0.018, 0.078, 0.164) * limb;
   pixel = vec4(mix(vec3(0.29, 0.56, 0.92), clamp(displayColor(color), 0.0, 1.0), disc),
    max(disc, halo));
  }`;

 let renderer, surfaceImage, cloudImage, frame = 0, drag;
 let visible = false, lastMotionTime = 0, needsDraw = true;
 let longitude = initialView.longitude, latitude = initialView.latitude;
 const orbitScene = createOrbitScene();

 function createOrbitScene() {
  const overlay = visual.querySelector('.landing-orbit-tracks');
  const ctx = overlay?.getContext('2d');
  if (!ctx) return null;

  const tau = Math.PI * 2;
  // Original six orbital inclinations, radii, phases and signed speeds.
  const orbits = [
   {tilt: .47, turn: .23, radius: 1.21, phase: -2.49, speed: 1},
   {tilt: 1.12, turn: 1.46, radius: 1.30, phase: -.83, speed: -.76},
   {tilt: -.82, turn: 2.65, radius: 1.25, phase: .82, speed: 1.22},
   {tilt: .76, turn: 3.41, radius: 1.33, phase: 2.05, speed: -.92},
   {tilt: -1.20, turn: 4.25, radius: 1.27, phase: 3.62, speed: .65},
   {tilt: .98, turn: 5.20, radius: 1.31, phase: 4.81, speed: -1.08}
  ];
  const badges = [...visual.querySelectorAll('.landing-globe-orbit .geo-node')];
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  const pause = visual.querySelector('#geo-pause');
  const reverse = visual.querySelector('#geo-direction');
  const controls = visual.querySelector('.map-toolbar');
  const instructions = visual.querySelector('.map-instructions');
  const constellation = Array.from({length: 82}, (_, index) => {
   const y = 1 - 2 * (index + .5) / 82;
   const distance = Math.sqrt(1 - y * y);
   const angle = index * 2.39996323;
   return {x: distance * Math.cos(angle), y, z: distance * Math.sin(angle)};
  });
  const edges = constellation.flatMap((point, index) => constellation
   .slice(index + 1).flatMap((other, offset) =>
    Math.hypot(point.x - other.x, point.y - other.y, point.z - other.z) < .48
     ? [[index, index + 1 + offset]] : []));

  function orbitPoint(orbit, phase) {
   const x = Math.cos(phase);
   const z = Math.sin(phase) * Math.cos(orbit.tilt);
   const cos = Math.cos(orbit.turn), sin = Math.sin(orbit.turn);
   return {
    x: (x * cos - z * sin) * orbit.radius,
    y: Math.sin(phase) * Math.sin(orbit.tilt) * orbit.radius,
    z: (x * sin + z * cos) * orbit.radius
   };
  }

  const paths = orbits.map(orbit => Array.from({length: 97}, (_, index) =>
   orbitPoint(orbit, index / 96 * tau)));
  let phase = 0, direction = 1, yaw = 0, pitch = 0, paused = false, hovering = false;
  let metrics, badgeSizes;

  function resize(width, height, ratio) {
   // Match the original stage, with space for the controls and the caption.
   const roof = 52, floor = height - 87;
   const radius = Math.min(width * .325, (floor - roof) * .39);
   const centerY = (roof + floor) / 2;
   const scale = Math.min(ratio, 2);
   const w = Math.round(width * scale), h = Math.round(height * scale);
   if (metrics?.width !== width || metrics?.height !== height) {
    visual.style.setProperty('--earth-center', centerY + 'px');
    visual.style.setProperty('--earth-preview-size', (2 * radius / .89) + 'px');
    badgeSizes = badges.map(badge => ({width: badge.offsetWidth, height: badge.offsetHeight}));
   }
   if (overlay.width !== w || overlay.height !== h) {
    overlay.width = w;
    overlay.height = h;
   }
   metrics = {width, height, radius, centerY, roof, floor};
   return metrics;
  }

  function projection(angle, tilt, flatten = 1) {
   const {width, centerY, radius} = metrics;
   const cos = Math.cos(angle), sin = Math.sin(angle);
   const polarCos = Math.cos(tilt), polarSin = Math.sin(tilt);
   return point => {
    const x = point.x * cos - point.z * sin;
    const z = point.x * sin + point.z * cos;
    return {
     x: width / 2 + x * radius,
     y: centerY + (point.y * polarCos - z * polarSin) * radius * flatten,
     z: point.y * polarSin + z * polarCos
    };
   };
  }

  function line(from, to) {
   ctx.moveTo(from.x, from.y);
   ctx.lineTo(to.x, to.y);
  }

  function drawTracks(projectedPaths, front) {
   ctx.strokeStyle = front ? 'rgba(105,189,246,.23)' : 'rgba(67,135,202,.12)';
   ctx.lineWidth = .7;
   ctx.beginPath();
   for (const path of projectedPaths) {
    for (let index = 1; index < path.length; index++) {
     const a = path[index - 1], b = path[index];
     if ((a.z + b.z >= 0) === front) line(a, b);
    }
   }
   ctx.stroke();
  }

  function drawConstellation() {
   const project = projection(longitude, -latitude);
   const projected = constellation.map(({x, y, z}) => project({
    x: x * 1.065, y: y * 1.065, z: z * 1.065
   }));
   ctx.strokeStyle = 'rgba(80,172,234,.12)';
   ctx.lineWidth = .65;
   ctx.beginPath();
   for (const [first, second] of edges) {
    const a = projected[first], b = projected[second];
    if (a.z >= 0 && b.z >= 0) line(a, b);
   }
   ctx.stroke();
   ctx.fillStyle = 'rgba(140,209,251,.56)';
   ctx.beginPath();
   projected.forEach((point, index) => {
    if (point.z < 0) return;
    const size = index % 9 === 0 ? 1.55 : .85;
    ctx.moveTo(point.x + size, point.y);
    ctx.arc(point.x, point.y, size, 0, tau);
   });
   ctx.fill();
  }

  function layoutBadges(project) {
   const {width, centerY, radius, roof, floor} = metrics;
   const centerX = width / 2;
   const items = badges.map((badge, index) => {
    const orbit = orbits[index];
    const angle = orbit.phase + phase * orbit.speed;
    const point = project(orbitPoint(orbit, angle));
    const depth = Math.max(-1, Math.min(1, point.z / orbit.radius));
    const scale = .94 + depth * .06;
    let {x, y} = point;
    const distance = Math.hypot(x - centerX, y - centerY);
    if (distance < radius * .83) {
     const radialAngle = distance < 1 ? angle : Math.atan2(y - centerY, x - centerX);
     x = centerX + Math.cos(radialAngle) * radius * .83;
     y = centerY + Math.sin(radialAngle) * radius * .83;
    }
    const {width: badgeWidth, height: badgeHeight} = badgeSizes[index];
    return {badge, orbit, angle, point, depth, scale, x, y,
     halfWidth: badgeWidth * scale / 2 + 4, halfHeight: badgeHeight * scale / 2 + 3};
   });
   function bound(item) {
    item.x = Math.max(item.halfWidth + 2, Math.min(width - item.halfWidth - 2, item.x));
    item.y = Math.max(roof + item.halfHeight, Math.min(floor - item.halfHeight, item.y));
   }
   items.forEach(bound);
   for (let pass = 0; pass < 24; pass++) {
    let changed = false;
    for (let first = 0; first < items.length; first++) {
     for (let second = first + 1; second < items.length; second++) {
      const a = items[first], b = items[second];
      const dx = b.x - a.x, dy = b.y - a.y;
      const overlapX = a.halfWidth + b.halfWidth - Math.abs(dx);
      const overlapY = a.halfHeight + b.halfHeight - Math.abs(dy);
      if (overlapX <= 0 || overlapY <= 0) continue;
      if (overlapX < overlapY) {
       const shift = (overlapX + .4) / 2 * (dx >= 0 ? 1 : -1);
       a.x -= shift;
       b.x += shift;
      } else {
       const shift = (overlapY + .4) / 2 * (dy >= 0 ? 1 : -1);
       a.y -= shift;
       b.y += shift;
      }
      bound(a);
      bound(b);
      changed = true;
     }
    }
    if (!changed) break;
   }
   return items;
  }

  function draw() {
   if (!metrics) return;
   const {width, height, centerY, radius} = metrics;
   const centerX = width / 2;
   ctx.setTransform(overlay.width / width, 0, 0, overlay.height / height, 0, 0);
   ctx.clearRect(0, 0, width, height);
   const project = projection(yaw, pitch, .86);
   const projectedPaths = paths.map(path => path.map(project));

   // The Earth masks the rear arcs. Front arcs and badges sit above the texture.
   ctx.save();
   ctx.beginPath();
   ctx.rect(0, 0, width, height);
   ctx.arc(centerX, centerY, radius, 0, tau, true);
   ctx.clip('evenodd');
   drawTracks(projectedPaths, false);
   drawConstellation();
   ctx.restore();
   drawTracks(projectedPaths, true);

   for (const {badge, orbit, angle, point, depth, scale, x, y} of layoutBadges(project)) {
    badge.style.transform = `translate(${x}px,${y}px) translate(-50%,-50%) scale(${scale})`;
    badge.style.zIndex = String(10 + Math.round((depth + 1) * 2));
    badge.style.setProperty('--badge-opacity', .88 + depth * .10);
    badge.classList.toggle('is-far', depth < 0);
    if (depth < 0 && Math.hypot(point.x - centerX, point.y - centerY) < radius) continue;
    const tail = project(orbitPoint(orbit, angle - .09 * Math.sign(orbit.speed * direction)));
    ctx.strokeStyle = 'rgba(120,191,239,.30)';
    ctx.lineWidth = .7;
    ctx.beginPath();
    line(tail, point);
    if (Math.hypot(x - point.x, y - point.y) > 14) line(point, {x, y});
    ctx.stroke();
    ctx.fillStyle = '#8ccff8';
    ctx.beginPath();
    ctx.arc(point.x, point.y, 1.6, 0, tau);
    ctx.fill();
   }
   visual.dataset.orbits = 'ready';
  }

  pause.addEventListener('click', () => {
   paused = !paused;
   pause.setAttribute('aria-pressed', String(paused));
   pause.textContent = paused ? '▶' : 'Ⅱ';
   lastMotionTime = 0;
   redraw();
  });
  reverse.addEventListener('click', () => {
   direction *= -1;
   reverse.setAttribute('aria-pressed', String(direction < 0));
   redraw();
  });
  visual.querySelector('#geo-reset').addEventListener('click', resetView);
  const badgeList = visual.querySelector('.landing-globe-orbit');
  badgeList.addEventListener('pointerover', () => { hovering = true; });
  badgeList.addEventListener('pointerout', event => {
   if (badgeList.contains(event.relatedTarget)) return;
   hovering = false;
   lastMotionTime = 0;
   redraw();
  });
  motion.addEventListener('change', () => {
   pause.disabled = motion.matches;
   lastMotionTime = 0;
   redraw();
  });
  pause.disabled = motion.matches;
  controls.hidden = false;
  instructions.hidden = false;

  return {
   resize, draw,
   isMoving() { return !motion.matches && !paused && !hovering; },
   advance(ms) { phase = (phase + .00011 * ms * direction) % tau; },
   rotate(dx, dy) {
    yaw = (yaw + dx) % tau;
    pitch = Math.max(-1.15, Math.min(1.15, pitch - dy));
   },
   reset() { yaw = 0; pitch = 0; phase = 0; }
  };
 }

 function showFallback() {
  renderer = undefined;
  visual.dataset.globeTexture = 'fallback';
  if (!orbitScene) {
   visual.removeAttribute('tabindex');
   visual.setAttribute('aria-label', '地球卫星影像');
   visual.setAttribute('role', 'img');
  }
  redraw();
 }

 function compile(gl, type, source) {
  const shader = gl.createShader(type);
  gl.shaderSource(shader, source);
  gl.compileShader(shader);
  if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
   throw new Error(gl.getShaderInfoLog(shader));
  }
  return shader;
 }

 function createRenderer() {
  const gl = canvas.getContext('webgl2', {alpha: true, premultipliedAlpha: false, antialias: false});
  if (!gl) throw new Error('WebGL2 is unavailable');

  const program = gl.createProgram();
  const vertex = compile(gl, gl.VERTEX_SHADER, vertexSource);
  const fragment = compile(gl, gl.FRAGMENT_SHADER, fragmentSource);
  gl.attachShader(program, vertex);
  gl.attachShader(program, fragment);
  gl.linkProgram(program);
  gl.deleteShader(vertex);
  gl.deleteShader(fragment);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
   throw new Error(gl.getProgramInfoLog(program));
  }

  gl.useProgram(program);
  const buffer = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const position = gl.getAttribLocation(program, 'position');
  gl.enableVertexAttribArray(position);
  gl.vertexAttribPointer(position, 2, gl.FLOAT, false, 0, 0);

  const sphereScale = gl.getUniformLocation(program, 'sphereScale');
  const sphereCenterY = gl.getUniformLocation(program, 'sphereCenterY');
  const rotation = gl.getUniformLocation(program, 'rotation');
  const maxTextureSize = gl.getParameter(gl.MAX_TEXTURE_SIZE);
  const anisotropic = gl.getExtension('EXT_texture_filter_anisotropic');

  function createTexture(unit, name, format) {
   const texture = gl.createTexture();
   gl.activeTexture(gl.TEXTURE0 + unit);
   gl.bindTexture(gl.TEXTURE_2D, texture);
   gl.texImage2D(gl.TEXTURE_2D, 0, format, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([0, 0, 0, 255]));
   gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
   gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
   gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
   gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
   if (anisotropic) {
    const strength = Math.min(8, gl.getParameter(anisotropic.MAX_TEXTURE_MAX_ANISOTROPY_EXT));
    gl.texParameterf(gl.TEXTURE_2D, anisotropic.TEXTURE_MAX_ANISOTROPY_EXT, strength);
   }
   gl.uniform1i(gl.getUniformLocation(program, name), unit);

   return image => {
    let source = image;
    if (image.naturalWidth > maxTextureSize) {
     source = document.createElement('canvas');
     source.width = maxTextureSize;
     source.height = Math.round(image.naturalHeight * maxTextureSize / image.naturalWidth);
     source.getContext('2d').drawImage(image, 0, 0, source.width, source.height);
    }
    gl.activeTexture(gl.TEXTURE0 + unit);
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.texImage2D(gl.TEXTURE_2D, 0, format, gl.RGBA, gl.UNSIGNED_BYTE, source);
    gl.generateMipmap(gl.TEXTURE_2D);
    if (gl.getError() !== gl.NO_ERROR) throw new Error('Globe texture could not be uploaded');
    return source.width || source.naturalWidth;
   };
  }

  const setSurface = createTexture(0, 'surface', gl.SRGB8_ALPHA8);
  const setClouds = createTexture(1, 'clouds', gl.RGBA8);
  const [maxWidth, maxHeight] = gl.getParameter(gl.MAX_VIEWPORT_DIMS);
  return {
   setSurface,
   setClouds,
   draw(width, height, ratio, geometry) {
    const scale = Math.min(ratio, 3, maxWidth / width, maxHeight / height);
    const w = Math.round(width * scale), h = Math.round(height * scale);
    if (canvas.width !== w || canvas.height !== h) {
     canvas.width = w;
     canvas.height = h;
    }
    gl.viewport(0, 0, w, h);
    const radius = geometry?.radius ?? Math.min(width, height) * .445;
    const centerY = geometry?.centerY ?? height / 2;
    gl.uniform2f(sphereScale, 2 * radius / width, 2 * radius / height);
    gl.uniform1f(sphereCenterY, 1 - 2 * centerY / height);
    gl.uniform2f(rotation, longitude, latitude);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
   }
  };
 }

 function redraw() {
  needsDraw = true;
  if (!frame && visible && !document.hidden) frame = requestAnimationFrame(drawFrame);
 }

 function drawFrame(stamp) {
  frame = 0;
  if (!visible || document.hidden) return;
  const moving = orbitScene?.isMoving() && !drag;
  const elapsed = lastMotionTime ? stamp - lastMotionTime : 0;
  if (moving && !lastMotionTime) lastMotionTime = stamp;
  if (moving && elapsed >= 42) {
   const dt = Math.min(elapsed, 65);
   lastMotionTime = stamp;
   longitude = (longitude - .000020 * dt + Math.PI * 2) % (Math.PI * 2);
   orbitScene.advance(dt);
   needsDraw = true;
  }
  if (!moving) lastMotionTime = 0;

  if (needsDraw) {
   needsDraw = false;
   const {width, height} = canvas.getBoundingClientRect();
   if (!width || !height) return;
   const ratio = window.devicePixelRatio || 1;
   const geometry = orbitScene?.resize(width, height, ratio);
   if (renderer && surfaceImage) {
    renderer.draw(width, height, ratio, geometry);
    if (visual.dataset.globeTexture !== 'ready') visual.dataset.globeTexture = 'ready';
   }
   if (visual.tabIndex < 0 && (orbitScene || (renderer && surfaceImage))) {
    visual.setAttribute('role', 'group');
    visual.setAttribute('aria-label', orbitScene
     ? '交互式地球与六个平台卫星轨道。' + interactionLabel
     : '交互式地球。' + interactionLabel);
    visual.tabIndex = 0;
   }
   orbitScene?.draw();
  }
  if (moving) frame = requestAnimationFrame(drawFrame);
 }

 function updateView(dx, dy) {
  longitude = (longitude - dx + Math.PI * 2) % (Math.PI * 2);
  latitude = Math.max(-1.35, Math.min(1.35, latitude + dy));
  orbitScene?.rotate(dx, dy);
  redraw();
 }

 function resetView() {
  ({longitude, latitude} = initialView);
  orbitScene?.reset();
  lastMotionTime = 0;
  redraw();
 }

 function uploadClouds() {
  if (!renderer || !cloudImage) return;
  try {
   renderer.setClouds(cloudImage);
   visual.dataset.globeClouds = 'ready';
  } catch {
   visual.dataset.globeClouds = 'unavailable';
  }
 }

 function loadImage(name, onLoad, onError) {
  const image = new Image();
  image.decoding = 'async';
  image.onload = () => onLoad(image);
  image.onerror = onError;
  image.src = new URL(name, assets).href;
 }

 function prepare() {
  try {
   renderer = createRenderer();
   if (surfaceImage) {
    visual.dataset.textureWidth = String(renderer.setSurface(surfaceImage));
    uploadClouds();
    redraw();
   }
  } catch {
   showFallback();
  }
 }

 canvas.addEventListener('webglcontextlost', event => {
  event.preventDefault();
  showFallback();
 });
 canvas.addEventListener('webglcontextrestored', prepare);

 visual.addEventListener('pointerdown', event => {
  if ((!renderer && !orbitScene) || !event.isPrimary || event.button !== 0 ||
      event.target.closest('button')) return;
  visual.focus({preventScroll: true});
  visual.setPointerCapture(event.pointerId);
  visual.classList.add('dragging');
  drag = {id: event.pointerId, x: event.clientX, y: event.clientY};
 });

 visual.addEventListener('pointermove', event => {
  if (drag?.id !== event.pointerId) return;
  updateView((event.clientX - drag.x) * .007, (event.clientY - drag.y) * .006);
  drag.x = event.clientX;
  drag.y = event.clientY;
 });

 visual.addEventListener('lostpointercapture', () => {
  drag = undefined;
  visual.classList.remove('dragging');
  redraw();
 });

 visual.addEventListener('keydown', event => {
  if ((!renderer && !orbitScene) || event.target !== visual) return;
  const rotations = {ArrowLeft: [-.15, 0], ArrowRight: [.15, 0], ArrowUp: [0, .12], ArrowDown: [0, -.12]};
  if (event.key === 'Home') {
   event.preventDefault();
   resetView();
  } else if (Object.hasOwn(rotations, event.key)) {
   event.preventDefault();
   updateView(...rotations[event.key]);
  }
 });

 new ResizeObserver(redraw).observe(visual);
 window.addEventListener('resize', redraw);
 document.addEventListener('visibilitychange', () => {
  lastMotionTime = 0;
  redraw();
 });
 let started = false;
 const inView = new IntersectionObserver(([entry]) => {
  visible = entry.isIntersecting;
  lastMotionTime = 0;
  redraw();
  if (!visible || started) return;
  started = true;
  prepare();
  if (!renderer) return;
  loadImage('globe-earth.jpg', image => {
   surfaceImage = image;
   if (!renderer) return;
   try {
    visual.dataset.textureWidth = String(renderer.setSurface(image));
    redraw();
   } catch {
    showFallback();
   }
  }, showFallback);
  loadImage('globe-clouds.jpg', image => {
   cloudImage = image;
   uploadClouds();
   redraw();
  }, () => { visual.dataset.globeClouds = 'unavailable'; });
 });
 inView.observe(visual);
})();
