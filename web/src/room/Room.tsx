import { useEffect, useRef, useState } from "react";
import { type Lights, RINGS, type View, levelFor, openRoom } from "./lights";
import stillHall from "./still-hall.webp";
import stillRoom from "./still-room.webp";
import stillSeat from "./still-seat.webp";

const ALL_ON = [1, 1, 1, 1, 1];

/**
 * The interview room, with one ring of light for each question. Fills its parent.
 *
 * It is decoration for a screen reader: every page that uses it also says the scores in text.
 */
export function Room({
  scores,
  waiting = null,
  view = null,
}: {
  /** In question order. Left out, every ring is on. */
  scores?: readonly (number | null)[];
  /** The question that breathes, counted from zero. */
  waiting?: number | null;
  /** Left out, the room is wide or tall to suit its place. */
  view?: View | null;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const lights = useRef<Lights | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    lights.current = openRoom(canvas.current!, view, () => setFailed(true));
    if (!lights.current) setFailed(true);
    return () => lights.current?.stop();
  }, [view]);
  const levels = JSON.stringify(scores?.map(levelFor) ?? ALL_ON);
  useEffect(() => lights.current?.set(JSON.parse(levels), waiting), [levels, waiting, view]);

  return (
    <div aria-hidden className="room absolute inset-0 overflow-hidden bg-[#050508]">
      {failed ? (
        <picture>
          {view ? null : <source media="(orientation: portrait)" srcSet={stillHall} />}
          <img src={view === "seat" ? stillSeat : stillRoom} alt="" className="size-full object-cover object-[80%_50%]" />
        </picture>
      ) : (
        <canvas ref={canvas} className="size-full" />
      )}
    </div>
  );
}

const SIZES = [4.55, 3.62, 2.78, 2.02, 1.34];

/** The same five rings as a small sign. A ring without a score stays dark. */
export function Rings({ scores, className = "" }: { scores?: readonly (number | null)[]; className?: string }) {
  return (
    <svg aria-hidden viewBox="-4.7 -2.65 9.4 5.3" className={className}>
      {SIZES.map((size, index) => {
        const level = scores ? Math.min(1, levelFor(scores[index])) : 1;
        return (
          <ellipse
            key={size}
            rx={size}
            ry={size * 0.55}
            className="stroke-surface stroke-[0.09]"
            style={{ fill: `color-mix(in oklab, ${RINGS[index]} ${Math.round(level * 100)}%, var(--unlit))` }}
          />
        );
      })}
    </svg>
  );
}
