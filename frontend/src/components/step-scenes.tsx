import type { ReactNode } from "react";

/* The four steps, each drawn in its own arch of light. Decoration: the words beside each say the same. */
const PAPER = "var(--color-ube-50)", INK = "var(--color-ube-900)", SOFT = "var(--color-ube-200)", GLOW = "var(--color-glow)", ICE = "var(--color-lamp-200)";

/** A small web page: a bar, a picture, a few lines. */
function Page({ x, y, w }: { x: number; y: number; w: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${w / 100})`}>
      <path d="M0 8a8 8 0 0 1 8-8h84a8 8 0 0 1 8 8v110H0z" fill={PAPER} />
      <circle cx="10" cy="9" r="2.5" fill={SOFT} /><circle cx="18" cy="9" r="2.5" fill={SOFT} /><rect x="58" y="6.500" width="32" height="5" rx="2.5" fill={SOFT} />
      <rect x="8" y="20" width="84" height="38" rx="4" fill={GLOW} /><rect x="16" y="30" width="44" height="6" rx="3" fill="#fff" /><rect x="16" y="41" width="26" height="6" rx="3" fill={ICE} />
      <rect x="8" y="68" width="24" height="24" rx="4" fill={SOFT} /><rect x="38" y="68" width="24" height="24" rx="4" fill={SOFT} /><rect x="68" y="68" width="24" height="24" rx="4" fill={SOFT} />
      <rect x="8" y="100" width="60" height="5" rx="2.500" fill={SOFT} />
    </g>
  );
}

const SCENES: Record<"built" | "shown" | "claimed" | "live", ReactNode> = {
  built: <Page x={68} y={128} w={104} />,
  shown: (
    <>
      <rect x="82" y="112" width="76" height="140" rx="12" fill={PAPER} /><rect x="108" y="119" width="24" height="4" rx="2" fill={SOFT} />
      <rect x="64" y="146" width="112" height="46" rx="10" fill={GLOW} />
      <path d="M82 167v-4a6 6 0 0 1 12 0v4" fill="none" stroke="#fff" strokeWidth="3" /><rect x="79" y="166" width="18" height="14" rx="3" fill="#fff" />
      <rect x="107" y="158" width="56" height="6" rx="3" fill="#fff" /><rect x="107" y="171" width="36" height="6" rx="3" fill={ICE} />
      <rect x="94" y="206" width="52" height="5" rx="2.500" fill={SOFT} /><rect x="94" y="218" width="36" height="5" rx="2.500" fill={SOFT} />
    </>
  ),
  claimed: (
    <>
      <circle cx="120" cy="134" r="25" fill={PAPER} /><path d="m109 135 8 8 15-17" fill="none" stroke={GLOW} strokeWidth="5.500" strokeLinecap="round" strokeLinejoin="round" />
      {[0, 1, 2, 3, 4, 5].map((i) => <g key={i}><rect x={58 + i * 21} y="180" width="18" height="26" rx="4" fill={PAPER} /><circle cx={67 + i * 21} cy="193" r="3.500" fill={INK} /></g>)}
    </>
  ),
  live: (
    <>
      <Page x={60} y={112} w={120} />
      <path d="M122 176h50a9 9 0 0 1 9 9v16a9 9 0 0 1-9 9h-32l-12 10v-10h-6a9 9 0 0 1-9-9v-16a9 9 0 0 1 9-9z" fill={INK} /><rect x="125" y="187" width="42" height="4" rx="2" fill="#fff" /><rect x="125" y="196" width="28" height="4" rx="2" fill={ICE} />
    </>
  ),
};

/** `lit`: how much light has come in, 0 to 1. */
export function StepScene({ step, lit }: { step: keyof typeof SCENES; lit: number }) {
  const arch = (inset: number) => `M${20 + inset} 252V${112}a${100 - inset} ${100 - inset} 0 0 1 ${200 - 2 * inset} 0v140`;
  const id = `step-${step}`;
  return (
    <svg viewBox="0 0 240 260" aria-hidden="true" className="gw-arch block w-full">
      <linearGradient id={`${id}-light`} x1="0" x2="0" y1="1" y2="0"><stop stopColor={GLOW} stopOpacity="0.95" /><stop offset="1" stopColor={GLOW} stopOpacity="0" /></linearGradient>
      <clipPath id={`${id}-in`}><path d={`${arch(26)}z`} /></clipPath>
      <g clipPath={`url(#${id}-in)`}>
        <rect width="240" height="260" fill="var(--color-ube-950)" />
        <rect y={252 - 214 * lit} width="240" height={214 * lit} fill={`url(#${id}-light)`} className="gw-fill" />
        {SCENES[step]}
      </g>
      {/* Light on an edge: a wide faint line, a narrower one, and a bright one on top. */}
      {[0, 13, 26].map((inset, i) => (
        <g key={inset} fill="none" stroke={ICE} opacity={0.45 + i * 0.25}>
          <path d={arch(inset)} strokeWidth="9" opacity="0.12" /><path d={arch(inset)} strokeWidth="4" opacity="0.25" /><path d={arch(inset)} strokeWidth="1.500" />
        </g>
      ))}
      <path d="M0 252h240" stroke={ICE} strokeWidth="1.500" opacity="0.8" />
    </svg>
  );
}
