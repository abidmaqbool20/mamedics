// MA Medics brand logo: the M mark (raster artwork from the company logo)
// beside a set-type "MA Medics" wordmark, teal and violet as in the logo.
// Rendered as SVG so callers keep sizing it with height classes.
//
// Exports:
//   <Logo />        full horizontal lockup (mark + wordmark)
//   <LogoMark />    the M mark alone (for tight spots)
//   <BrandSplash /> full-screen brand moment for document/route loading
//   <LogoLoader />  centered pulsing mark for heavy in-shell loads

import type { SVGProps } from "react";
import { cn } from "@openbooks/ui";
import { BRAND } from "../lib/brand";

const INK_CLASS = "text-slate-900 dark:text-slate-100";
const MARK_SRC = "/brand/ma-medics-mark.png";

// static: fully drawn, no motion.
// loop:   scales in, then pulses (loaders).
// draw:   scales in once (splash).
// intro:  scales in once, then holds (login stage).
type Mode = "static" | "loop" | "draw" | "intro";

function markClass(mode: Mode): string | undefined {
  if (mode === "loop") return "brand-mark-loop";
  if (mode === "draw" || mode === "intro") return "brand-mark-in";
  return undefined;
}

function Mark({ mode, x = 0, y = 0, size = 48 }: { mode: Mode; x?: number; y?: number; size?: number }) {
  return (
    <image
      href={MARK_SRC}
      x={x}
      y={y}
      width={size}
      height={size}
      preserveAspectRatio="xMidYMid meet"
      className={markClass(mode)}
    />
  );
}

function WordmarkText({ mode }: { mode: Mode }) {
  const fadeCls = mode === "draw" || mode === "intro" ? "brand-word-in" : undefined;
  return (
    <text
      x={60}
      y={39}
      fontSize={30}
      fontWeight={800}
      letterSpacing={-0.8}
      fontFamily="ui-sans-serif, system-ui, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"
      className={fadeCls}
    >
      <tspan className="text-[#0f766e] dark:text-[#2dd4bf]" fill="currentColor">
        MA
      </tspan>
      <tspan className="text-[#7c3aed] dark:text-[#c4b5fd]" fill="currentColor">
        {" Medics"}
      </tspan>
    </text>
  );
}

type LogoProps = SVGProps<SVGSVGElement> & { animated?: boolean; draw?: boolean; intro?: boolean };

function modeOf({ animated, draw, intro }: Pick<LogoProps, "animated" | "draw" | "intro">): Mode {
  return intro ? "intro" : draw ? "draw" : animated ? "loop" : "static";
}

export function LogoMark({ animated, draw, intro, className, ...rest }: LogoProps) {
  return (
    <svg
      viewBox="0 0 48 56"
      aria-hidden
      className={cn("h-7 w-auto", INK_CLASS, className)}
      {...rest}
    >
      <Mark mode={modeOf({ animated, draw, intro })} y={4} />
    </svg>
  );
}

export function Logo({ animated, draw, intro, className, ...rest }: LogoProps) {
  const mode = modeOf({ animated, draw, intro });
  return (
    <svg
      // 220 wide: "MA Medics" in 30px heavy type runs ~150 units from x=60
      // across the system font stack, with room so the final "s" never clips.
      viewBox="0 0 220 56"
      role="img"
      aria-label={BRAND.company}
      className={cn("h-8 w-auto", INK_CLASS, className)}
      {...rest}
    >
      <Mark mode={mode} y={4} />
      <WordmarkText mode={mode} />
    </svg>
  );
}

/** Full-screen brand moment used by the splash screen and route fallbacks. */
export function BrandSplash() {
  return (
    <div className="grid h-full w-full place-items-center bg-slate-50 dark:bg-slate-950">
      <Logo draw className="h-12 w-auto sm:h-14" />
    </div>
  );
}

/** Centered pulsing mark for heavy in-shell loading states. */
export function LogoLoader({ label }: { label?: string }) {
  return (
    <div className="flex h-full min-h-48 w-full flex-col items-center justify-center gap-3">
      <LogoMark animated className="h-10 w-auto" />
      {label ? <p className="text-sm text-slate-500 dark:text-slate-400">{label}</p> : null}
    </div>
  );
}
