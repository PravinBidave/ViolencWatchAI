// Alarm tone synthesised with the Web Audio API (no audio asset to load or host).
type AudioCtor = typeof AudioContext;
let context: AudioContext | null = null;

function audioContext(): AudioContext | null {
  if (context) return context;
  const Ctor: AudioCtor | undefined = window.AudioContext ?? (window as unknown as { webkitAudioContext?: AudioCtor }).webkitAudioContext;
  if (!Ctor) return null;
  context = new Ctor();
  return context;
}

// Browsers keep audio suspended until a user gesture; call this from the first click/keypress.
export function primeAudio(): void {
  const ctx = audioContext();
  if (ctx?.state === "suspended") void ctx.resume();
}

// Three two-tone pulses (~1 s). Returns false if the browser cannot play audio yet.
export function playAlarm(): boolean {
  const ctx = audioContext();
  if (!ctx) return false;
  if (ctx.state === "suspended") void ctx.resume();
  const start = ctx.currentTime + 0.02;
  for (let i = 0; i < 3; i += 1) {
    const t = start + i * 0.32;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "square";
    osc.frequency.setValueAtTime(880, t);
    osc.frequency.setValueAtTime(660, t + 0.14);
    gain.gain.setValueAtTime(0.0001, t);
    gain.gain.exponentialRampToValueAtTime(0.16, t + 0.02);
    gain.gain.exponentialRampToValueAtTime(0.0001, t + 0.28);
    osc.connect(gain).connect(ctx.destination);
    osc.start(t);
    osc.stop(t + 0.3);
  }
  return ctx.state === "running";
}
