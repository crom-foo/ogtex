import { invoke } from '@tauri-apps/api/core';
import { getVersion } from '@tauri-apps/api/app';
import { getCurrentWindow } from '@tauri-apps/api/window';
import { open } from '@tauri-apps/plugin-dialog';
import './style.css';

type ImageInfo = {
  name: string; width: number; height: number; channels: number; bits: number;
  bytes: number; format: string; preview: string; codec: string | null; stripeHeight: number | null;
};
type FolderImage = { name: string; path: string };
type Comparison = { equal: boolean; message: string };
type Channel = 'all' | 'gray' | 'red' | 'green' | 'blue' | 'alpha';
type ResizeDirection = Parameters<ReturnType<typeof getCurrentWindow>['startResizeDragging']>[0];

const element = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const viewport = element<HTMLElement>('viewport');
const canvas = element<HTMLCanvasElement>('canvas');
const context = canvas.getContext('2d', { willReadFrequently: true })!;
const menu = element<HTMLElement>('menu');
const menuButton = element<HTMLButtonElement>('menu-button');
const appWindow = getCurrentWindow();
const viewer = element<HTMLElement>('viewer');
const toolbar = element<HTMLElement>('toolbar');
let image: ImageInfo | null = null;
let rgba: Uint8ClampedArray | null = null;
let channel: Channel = 'all';
let zoom = 1, panX = 0, panY = 0;
let fitMode = true;
let currentPath = '';
let folderImages: FolderImage[] = [];
let folderIndex = -1;
let loadRequest = 0;
let loadQueue: Promise<void> = Promise.resolve();
let resizeAnimationTimer: number | undefined;
let pinned = false;
let drag: { id: number; x: number; y: number; panX: number; panY: number } | null = null;
let sampleSequence = 0;
let lastSampleAt = 0;
let noticeTimer: number | undefined;
let toolbarTimer: number | undefined;
let pointerInToolbar = false;
const toolbarRevealDistance = toolbar.offsetHeight;
const toolbarKeepOpenDistance = toolbarRevealDistance;
const toolbarHideDelay = 60;
function revealToolbar() {
  window.clearTimeout(toolbarTimer);
  toolbarTimer = undefined;
  viewer.classList.add('toolbar-visible');
}
function scheduleToolbarHide() {
  if (toolbarTimer !== undefined || !viewer.classList.contains('toolbar-visible')) return;
  toolbarTimer = window.setTimeout(() => {
    toolbarTimer = undefined;
    if (!pointerInToolbar && menu.hidden && !toolbar.querySelector(':focus-visible')) {
      viewer.classList.remove('toolbar-visible');
    }
  }, toolbarHideDelay);
}
function updateToolbarHover(e: PointerEvent) {
  const y = e.clientY - viewer.getBoundingClientRect().top;
  pointerInToolbar = y >= 0 && y <= (viewer.classList.contains('toolbar-visible')
    ? toolbarKeepOpenDistance : toolbarRevealDistance);
  if (pointerInToolbar) revealToolbar();
  else scheduleToolbarHide();
}
viewer.addEventListener('pointerenter', updateToolbarHover);
viewer.addEventListener('pointermove', updateToolbarHover);
viewer.addEventListener('pointerleave', () => { pointerInToolbar = false; scheduleToolbarHide(); });
toolbar.addEventListener('focusout', () => scheduleToolbarHide());

const maximizeButton = element<HTMLButtonElement>('maximize-button');
let wasMaximized: boolean | null = null;
async function syncWindowControls() {
  try {
    const maximized = await appWindow.isMaximized();
    if (wasMaximized !== null && wasMaximized !== maximized) animateWindowResize();
    wasMaximized = maximized;
    element('maximize-icon').toggleAttribute('hidden', maximized);
    element('restore-icon').toggleAttribute('hidden', !maximized);
    const label = maximized ? 'Restore' : 'Maximize';
    maximizeButton.title = label;
    maximizeButton.setAttribute('aria-label', label);
    viewer.classList.toggle('window-maximized', maximized);
  } catch (error) { notice(String(error)); }
}
element('minimize-button').addEventListener('click', () => {
  void appWindow.minimize().catch(error => notice(String(error)));
});
maximizeButton.addEventListener('click', () => {
  animateWindowResize();
  void appWindow.toggleMaximize().then(syncWindowControls).catch(error => notice(String(error)));
});
element('close-button').addEventListener('click', () => {
  void appWindow.close().catch(error => notice(String(error)));
});
void syncWindowControls();
void appWindow.onResized(() => { void syncWindowControls(); }).catch(error => notice(String(error)));

function selectChannel(next: Channel) {
  if (!image) return;
  const available = next === 'all' || (next === 'gray' && image.channels <= 2)
    || (['red', 'green', 'blue'].includes(next) && image.channels >= 3)
    || (next === 'alpha' && (image.channels === 2 || image.channels === 4));
  if (!available) { notice('This channel is not present in the image'); return; }
  channel = next; drawChannel();
}

function notice(message: string) {
  const node = element('notice');
  node.textContent = message;
  node.hidden = false;
  window.clearTimeout(noticeTimer);
  noticeTimer = window.setTimeout(() => { node.hidden = true; }, 3500);
}
function dialog(title: string, message: string) {
  element('dialog-title').textContent = title;
  element('dialog-text').textContent = message;
  element('dialog-backdrop').hidden = false;
  element('dialog-close').focus();
}
function hideDialog() { element('dialog-backdrop').hidden = true; viewport.focus(); }
element('dialog-close').addEventListener('click', hideDialog);

const aboutDialog = element<HTMLDialogElement>('about-dialog');
function showAbout() {
  element('about-version').textContent = 'OGTEX Viewer';
  aboutDialog.showModal();
  void getVersion().then(version => {
    element('about-version').textContent = `Version ${version}`;
  }).catch(() => {});
}
element('about-close').addEventListener('click', () => aboutDialog.close());
element('about-repository').addEventListener('click', e => {
  e.preventDefault();
  void invoke('open_repository').catch(error => notice(String(error)));
});
aboutDialog.addEventListener('click', e => {
  if (e.target !== aboutDialog) return;
  const rect = aboutDialog.getBoundingClientRect();
  if (e.clientX < rect.left || e.clientX > rect.right || e.clientY < rect.top || e.clientY > rect.bottom) aboutDialog.close();
});
aboutDialog.addEventListener('close', () => viewport.focus());

function applyTransform() {
  canvas.style.transform = `translate(${panX}px, ${panY}px) scale(${zoom})`;
  element('zoom-label').textContent = `${Math.round(zoom * 100)}%`;
}
function fitView() {
  if (!image) return;
  fitMode = true;
  zoom = Math.min(viewport.clientWidth / image.width, viewport.clientHeight / image.height);
  panX = (viewport.clientWidth - image.width * zoom) / 2;
  panY = (viewport.clientHeight - image.height * zoom) / 2;
  applyTransform();
}
function changeZoom(factor: number, x = viewport.clientWidth / 2, y = viewport.clientHeight / 2) {
  if (!image) return;
  fitMode = false;
  const next = Math.min(32, Math.max(0.01, zoom * factor));
  panX = x - (x - panX) * next / zoom;
  panY = y - (y - panY) * next / zoom;
  zoom = next;
  applyTransform();
}
function actualSize() {
  if (!image) return;
  fitMode = false;
  zoom = 1;
  panX = (viewport.clientWidth - image.width) / 2;
  panY = (viewport.clientHeight - image.height) / 2;
  applyTransform();
}
function animateWindowResize() {
  viewport.classList.add('animate-resize');
  window.clearTimeout(resizeAnimationTimer);
  resizeAnimationTimer = window.setTimeout(() => viewport.classList.remove('animate-resize'), 300);
}
let previousViewportWidth = viewport.clientWidth;
let previousViewportHeight = viewport.clientHeight;
new ResizeObserver(() => {
  const width = viewport.clientWidth, height = viewport.clientHeight;
  if (!width || !height || (width === previousViewportWidth && height === previousViewportHeight)) return;
  if (image) {
    if (fitMode) fitView();
    else {
      panX += (width - previousViewportWidth) / 2;
      panY += (height - previousViewportHeight) / 2;
      applyTransform();
    }
  }
  previousViewportWidth = width;
  previousViewportHeight = height;
}).observe(viewport);
function drawChannel() {
  if (!image || !rgba) return;
  let display = rgba;
  if (channel !== 'all') {
    display = new Uint8ClampedArray(rgba.length);
    const index = channel === 'green' ? 1 : channel === 'blue' ? 2 : channel === 'alpha' ? 3 : 0;
    for (let i = 0; i < rgba.length; i += 4) {
      const value = rgba[i + index];
      display[i] = display[i + 1] = display[i + 2] = value;
      display[i + 3] = 255;
    }
  }
  const data = new ImageData(new Uint8ClampedArray(display), image.width, image.height);
  context.putImageData(data, 0, 0);
}
const fileOptions = {
  multiple: false, directory: false,
  filters: [{ name: 'Images', extensions: ['ogtex', 'og14', 'png', 'jpg', 'jpeg', 'webp', 'gif', 'bmp'] },
    { name: 'All files', extensions: ['*'] }],
};
const pathKey = (path: string) => path.replaceAll('\\', '/').toLowerCase();
const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: 'base' });
function fileSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 ** 2) return `${(bytes / 1024).toFixed(1)} KiB`;
  return `${(bytes / 1024 ** 2).toFixed(1)} MiB`;
}
async function refreshFolder(path: string, request: number) {
  try {
    const entries = await invoke<FolderImage[]>('list_folder_images', { path });
    if (request !== loadRequest) return;
    entries.sort((a, b) => collator.compare(a.name, b.name) || a.name.localeCompare(b.name));
    folderImages = entries;
    folderIndex = entries.findIndex(entry => pathKey(entry.path) === pathKey(path));
  } catch {
    if (request === loadRequest) { folderImages = []; folderIndex = -1; }
  }
}
function loadPath(path: string, fromFolder = false): Promise<void> {
  const request = ++loadRequest;
  if (!fromFolder) { folderImages = []; folderIndex = -1; }
  loadQueue = loadQueue.then(async () => {
    if (request !== loadRequest) return;
    try {
      notice('Opening image…');
      const result = await invoke<ImageInfo>('open_image', { path });
      if (request !== loadRequest) return;
      const binary = atob(result.preview);
      const pixels = new Uint8ClampedArray(binary.length);
      for (let i = 0; i < binary.length; i++) pixels[i] = binary.charCodeAt(i);
      image = result; rgba = pixels; channel = 'all'; currentPath = path;
      ++sampleSequence;
      canvas.width = result.width; canvas.height = result.height;
      canvas.hidden = false;
      element('empty').hidden = true;
      element('status').hidden = false;
      element('zoom-label').hidden = false;
      viewport.classList.add('has-image');
      element('filename').textContent = result.name;
      element('details').textContent = `${result.width} × ${result.height} · ${result.bits} bit · ${result.channels} ch · ${result.format} · ${fileSize(result.bytes)}`;
      element('pixel').textContent = '';
      drawChannel(); fitView();
      if (fromFolder) folderIndex = folderImages.findIndex(entry => pathKey(entry.path) === pathKey(path));
      else void refreshFolder(path, request);
      notice(`Opened ${result.name}`);
    } catch (error) {
      if (request !== loadRequest) return;
      if (currentPath) void refreshFolder(currentPath, request);
      dialog('Could not open image', String(error));
    }
  });
  return loadQueue;
}
function navigateImage(direction: number) {
  if (folderIndex < 0 || folderImages.length < 2) return;
  folderIndex = (folderIndex + direction + folderImages.length) % folderImages.length;
  void loadPath(folderImages[folderIndex].path, true);
}
async function chooseImage(compare = false) {
  try {
    const path = await open(fileOptions);
    if (typeof path !== 'string') return;
    if (compare) {
      const result = await invoke<Comparison>('compare_image', { path });
      dialog(result.equal ? 'Bit exact match' : 'Images differ', result.message);
    } else await loadPath(path);
  } catch (error) { dialog('Image operation failed', String(error)); }
}
element('open-button').addEventListener('click', () => void chooseImage());
function hideMenu() {
  menu.hidden = true; menuButton.setAttribute('aria-expanded', 'false');
  if (menu.contains(document.activeElement) || toolbar.contains(document.activeElement)) viewport.focus();
  scheduleToolbarHide();
}
function addItem(label: string, action: () => void, hint = '', disabled = false) {
  const button = document.createElement('button');
  button.className = 'menu-item'; button.setAttribute('role', 'menuitem'); button.disabled = disabled;
  const text = document.createElement('span'); text.textContent = label;
  const key = document.createElement('small'); key.textContent = hint;
  button.append(text, key);
  button.addEventListener('click', () => { hideMenu(); action(); });
  menu.append(button);
}
function separator() { menu.append(document.createElement('hr')); }
function showMenu(x: number, y: number) {
  menu.replaceChildren();
  addItem(image ? 'Change Image…' : 'Open Image…', () => void chooseImage(), 'Ctrl+O');
  addItem('Compare With…', () => void chooseImage(true), '', !image);
  separator();
  addItem('Previous Image', () => navigateImage(-1), '←', folderIndex < 0 || folderImages.length < 2);
  addItem('Next Image', () => navigateImage(1), '→', folderIndex < 0 || folderImages.length < 2);
  addItem('Fit Image', fitView, 'F', !image);
  addItem('Actual Size', actualSize, '1', !image);
  if (image) {
    separator();
    const heading = document.createElement('div'); heading.className = 'menu-heading'; heading.textContent = 'Channels'; menu.append(heading);
    const channels: [Channel, string][] = [['all', 'Composite']];
    if (image.channels <= 2) channels.push(['gray', 'Gray']);
    else channels.push(['red', 'Red'], ['green', 'Green'], ['blue', 'Blue']);
    if (image.channels === 2 || image.channels === 4) channels.push(['alpha', 'Alpha']);
    const shortcuts: Partial<Record<Channel, string>> = { all: 'C', red: 'R', green: 'G', blue: 'B', alpha: 'A' };
    for (const [id, label] of channels) addItem(label, () => selectChannel(id),
      `${shortcuts[id] ?? ''}${channel === id ? ' ✓' : ''}`.trim());
    addItem('Image Information…', () => {
      if (!image) return;
      const lines = [image.name, `${image.width} × ${image.height}`,
        `${image.bits} bit · ${image.channels} channel(s)`,
        `${image.format} · ${fileSize(image.bytes)} (${image.bytes.toLocaleString()} bytes)`];
      if (image.codec) lines.push(`Compression mode: ${image.codec}`);
      if (image.stripeHeight !== null) lines.push(`Stripe height: ${image.stripeHeight || 'Full image'}`);
      dialog('Image Information', lines.join('\n'));
    });
  }
  separator();
  addItem('Reset Window Position', () => { void appWindow.center().catch(e => notice(String(e))); });
  addItem('Always on Top', () => {
    const next = !pinned;
    void appWindow.setAlwaysOnTop(next).then(() => { pinned = next; notice(pinned ? 'Always on Top enabled' : 'Always on Top disabled'); }).catch(e => notice(String(e)));
  }, pinned ? '✓' : '');
  separator();
  addItem('About OGTEX Viewer…', showAbout);
  addItem('Exit OGTEX Viewer', () => { void appWindow.close(); });
  menu.hidden = false;
  menu.style.left = '0px'; menu.style.top = '0px';
  menu.style.left = `${Math.max(0, Math.min(x, window.innerWidth - menu.offsetWidth - 3))}px`;
  menu.style.top = `${Math.max(0, Math.min(y, window.innerHeight - menu.offsetHeight - 3))}px`;
  menuButton.setAttribute('aria-expanded', 'true');
  menu.querySelector('button')?.focus();
}
menuButton.addEventListener('click', () => {
  if (!menu.hidden) hideMenu();
  else { const rect = menuButton.getBoundingClientRect(); showMenu(rect.left, rect.bottom + 4); }
});
document.addEventListener('contextmenu', e => {
  e.preventDefault();
  if (!aboutDialog.open && element('dialog-backdrop').hidden) showMenu(e.clientX, e.clientY);
});
document.addEventListener('pointerdown', e => {
  if (!menu.contains(e.target as Node) && !menuButton.contains(e.target as Node)) hideMenu();
});
element('drag-handle').addEventListener('pointerdown', e => {
  if (e.button === 0) { e.preventDefault(); void appWindow.startDragging().catch(err => notice(String(err))); }
});
viewport.addEventListener('pointerdown', e => {
  viewport.classList.remove('animate-resize');
  if (e.button !== 0 || (e.target as HTMLElement).closest('button')) return;
  if (!image) { void appWindow.startDragging().catch(err => notice(String(err))); return; }
  drag = { id: e.pointerId, x: e.clientX, y: e.clientY, panX, panY };
  viewport.setPointerCapture(e.pointerId); viewport.classList.add('panning');
});
viewport.addEventListener('pointermove', e => {
  if (drag) {
    fitMode = false;
    panX = drag.panX + e.clientX - drag.x; panY = drag.panY + e.clientY - drag.y;
    applyTransform(); return;
  }
  if (!image || Date.now() - lastSampleAt < 100) return;
  const rect = viewport.getBoundingClientRect();
  const x = Math.floor((e.clientX - rect.left - panX) / zoom);
  const y = Math.floor((e.clientY - rect.top - panY) / zoom);
  if (x < 0 || y < 0 || x >= image.width || y >= image.height) { element('pixel').textContent = ''; return; }
  lastSampleAt = Date.now();
  const sequence = ++sampleSequence;
  void invoke<number[]>('sample_pixel', { x, y }).then(values => {
    if (sequence === sampleSequence) element('pixel').textContent = `${x}, ${y} · [${values.join(', ')}]`;
  }).catch(() => {});
});
function stopDrag() { drag = null; viewport.classList.remove('panning'); }
viewport.addEventListener('pointerup', stopDrag);
viewport.addEventListener('pointercancel', stopDrag);
viewport.addEventListener('wheel', e => {
  if (!image) return;
  viewport.classList.remove('animate-resize');
  e.preventDefault();
  const rect = viewport.getBoundingClientRect();
  changeZoom(Math.exp(-e.deltaY * 0.0015), e.clientX - rect.left, e.clientY - rect.top);
}, { passive: false });
document.addEventListener('keydown', e => {
  if (aboutDialog.open) return;
  if (e.key === 'Escape') { hideMenu(); if (!element('dialog-backdrop').hidden) hideDialog(); return; }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'o') { e.preventDefault(); void chooseImage(); return; }
  if (e.ctrlKey || e.metaKey || e.altKey || !menu.hidden || !element('dialog-backdrop').hidden) return;
  if ((e.key === 'ArrowLeft' || e.key === 'ArrowRight') && image) {
    e.preventDefault(); navigateImage(e.key === 'ArrowLeft' ? -1 : 1); return;
  }
  const channelKeys: Record<string, Channel> = { r: 'red', g: 'green', b: 'blue', a: 'alpha', c: 'all' };
  const selected = channelKeys[e.key.toLowerCase()];
  if (selected && image) { e.preventDefault(); selectChannel(selected); return; }
  if (e.key.toLowerCase() === 'f') fitView();
  if (e.key === '+' || e.key === '=') changeZoom(1.25);
  if (e.key === '-') changeZoom(0.8);
  if (e.key === '1') actualSize();
});
const directions: [string, ResizeDirection][] = [
  ['n', 'North'], ['s', 'South'], ['e', 'East'], ['w', 'West'],
  ['ne', 'NorthEast'], ['nw', 'NorthWest'], ['se', 'SouthEast'], ['sw', 'SouthWest'],
];
for (const [name, direction] of directions) {
  const handle = document.createElement('div'); handle.className = `resize ${name}`;
  handle.addEventListener('pointerdown', e => {
    e.preventDefault(); e.stopPropagation();
    void appWindow.startResizeDragging(direction).catch(err => notice(String(err)));
  });
  element('resize-handles').append(handle);
}
void appWindow.onDragDropEvent(event => {
  const payload = event.payload;
  if (payload.type === 'enter') {
    const supported = payload.paths.some(path => /\.(og14|ogtex|png|jpe?g|webp|gif|bmp)$/i.test(path));
    viewer.classList.toggle('file-dragging', supported);
  } else if (payload.type === 'leave' || payload.type === 'drop') {
    viewer.classList.remove('file-dragging');
    if (payload.type === 'drop') {
      const path = payload.paths.find(path => /\.(og14|ogtex|png|jpe?g|webp|gif|bmp)$/i.test(path));
      if (path) void loadPath(path);
    }
  }
}).catch(err => notice(String(err)));
