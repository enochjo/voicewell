import { useId, useRef } from "react";
import { motionTime, tokenNumber } from "../look/token_values";
import { clock } from "../world/clock";
import { whenResized } from "../world/visible_height";
import { whenItNears } from "./beside_the_tab";
import { whenItSlides } from "./gliding";
import { type Around, type BubbleAndCircle, useDrawnAround } from "./hooks/drawn_around";
import { type Counts, dashed, evenCount } from "./shape_dashes";
import { edgesOf, type Outline, type Sizes, sizesOf } from "./shape_edges";
import { held } from "./share";
import "./shape.css";

export function InkedShape(around: Around) {
  const lines = useRef<SVGSVGElement>(null);
  const ink = useId();
  useDrawnAround(inkAround, lines, around);
  return (
    <svg className="shape inked" ref={lines} aria-hidden="true">
      <radialGradient id={ink} gradientUnits="userSpaceOnUse">
        <stop className="ink" />
        <stop className="ink-spent" offset="1" />
      </radialGradient>
      <path fill={`url(#${ink})`} />
      <path className="ink-of-circle" />
    </svg>
  );
}

function inkAround(lines: SVGSVGElement, around: BubbleAndCircle): () => void {
  const [gradient, ofBubble, ofCircle] = lines.children;
  const measured = () => ({ sizes: sizesOf(lines, around, 0), ink: inkFor(around.circlePlace) });
  let now = measured();
  return keptDrawn(lines, around, {
    sizes: () => now.sizes,
    resized: () => {
      now = measured();
    },
    draw: (nearness) => {
      const { sizes, ink } = now;
      const { bubble, circle } = edgesOf(sizes, nearness);
      const spread = ink.clear + ink.spreads * nearness;
      ofBubble?.setAttribute("d", bubble.path);
      ofCircle?.setAttribute("d", nearness === 0 || circle === null ? "" : circle.path);
      gradient?.setAttribute("cx", `${sizes.right}`);
      gradient?.setAttribute("cy", `${ink.from}`);
      gradient?.setAttribute("r", `${spread}`);
      gradient?.firstElementChild?.setAttribute("offset", `${ink.solid / spread}`);
      lines.style.setProperty("--inked", `${Math.min(1, (sizes.melts * nearness) / ink.inOnceMelted)}`);
    },
  }).stop;
}

function inkFor(circlePlace: Element) {
  const across = circlePlace.getBoundingClientRect().width;
  return {
    from: across * tokenNumber("--ink-from"),
    solid: across * tokenNumber("--ink-solid"),
    clear: across * tokenNumber("--ink-clear"),
    spreads: tokenNumber("--ink-spreads"),
    inOnceMelted: tokenNumber("--ink-in-once-melted"),
  };
}

export function DashedShape(around: Around) {
  const lines = useRef<SVGSVGElement>(null);
  useDrawnAround(dashesAround, lines, around);
  return (
    <svg className="shape dashed" ref={lines} aria-hidden="true">
      <path />
      {around.continues ? null : <path />}
    </svg>
  );
}

function dashesAround(lines: SVGSVGElement, around: BubbleAndCircle): () => void {
  const [ofBubble, ofCircle] = lines.children;
  const within = Number.parseFloat(getComputedStyle(lines).strokeWidth) / 2;
  const measured = () => {
    const sizes = sizesOf(lines, around, within);
    const { bubble, circle } = edgesOf(sizes, 0);
    return { sizes, long: bubble.long, even: evenCount(bubble), circles: circle === null ? 0 : evenCount(circle) };
  };
  let now = measured();
  let count = now.even;
  let stopEvening: () => void = () => undefined;
  const drawn = keptDrawn(lines, around, {
    sizes: () => now.sizes,
    resized: () => {
      stopEvening();
      const spacing = now.long / count;
      now = measured();
      const evensIn = motionTime("--motion-dashes-even");
      count = evensIn === 0 ? now.even : now.long / spacing;
      if (count !== now.even) {
        stopEvening = clock.after(motionTime("--motion-dashes-wait"), () => evenOut(evensIn));
      }
    },
    draw: (nearness) => {
      const { bubble, circle } = edgesOf(now.sizes, nearness);
      drawLine(ofBubble, bubble, { own: count, joining: now.circles });
      drawLine(ofCircle, circle, { own: now.circles, joining: 0 });
    },
  });
  const evenOut = (evensIn: number) => {
    const [off, start] = [count - now.even, clock.now()];
    stopEvening = clock.frames((at) => {
      const left = 1 - held((at - start) / evensIn);
      count = now.even + off * left * left;
      drawn.again();
      if (left === 0) {
        stopEvening();
      }
    });
  };
  return () => {
    drawn.stop();
    stopEvening();
  };
}

function keptDrawn(
  lines: SVGSVGElement,
  { bubble, circlePlace }: BubbleAndCircle,
  {
    sizes,
    resized,
    draw,
  }: { readonly sizes: () => Sizes; readonly resized: () => void; readonly draw: (nearness: number) => void },
): { readonly again: () => void; readonly stop: () => void } {
  let nearness = 0;
  const again = () => {
    const { top, circleGoes } = sizes();
    draw(nearness);
    lines.style.translate = `0 ${top}px`;
    circlePlace.style.translate = `${-circleGoes * nearness}px ${top}px`;
  };
  const measuredAgain = () => {
    resized();
    again();
  };
  const stopHearing = whenResized([lines, bubble, circlePlace], measuredAgain);
  const stopSliding = whenItSlides(bubble, measuredAgain);
  const letGo = whenItNears(
    bubble,
    () => sizes().top + sizes().circle,
    (now) => {
      nearness = now;
      again();
    },
  );
  return {
    again,
    stop: () => {
      letGo();
      stopHearing();
      stopSliding();
      lines.style.translate = "";
      circlePlace.style.translate = "";
    },
  };
}

function drawLine(line: Element | undefined, outline: Outline | null, counts: Counts): void {
  const { path, dashes } = outline === null ? { path: "", dashes: "" } : dashed(outline, counts);
  line?.setAttribute("d", path);
  line?.setAttribute("stroke-dasharray", dashes);
}
