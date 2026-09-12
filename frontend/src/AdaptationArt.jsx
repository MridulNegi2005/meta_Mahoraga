import { useEffect } from "react";
import WheelPlane from "./WheelPlane";
import { defaultWheelRotation } from "./wheelSettings";
import { animate, useMotionValue, useReducedMotion } from "framer-motion";

const foreground = "M252 88 L296 126 L365 150 L334 105 L376 143 L445 172 L476 178 L497 194 L517 225 L519 215 L531 209 L540 204 L551 207 L565 202 L580 209 L590 230 L609 231 L632 217 L729 207 L798 186 L850 157 L808 203 L746 238 L680 264 L621 277 L655 284 L704 323 L790 367 L715 351 L660 329 L645 376 L1086 380 L1086 1448 L0 1448 L0 380 L388 337 L430 309 L452 290 L385 306 L261 312 L335 288 L413 258 L446 250 L422 237 L386 209 L359 180 L305 140 Z";
export default function AdaptationArt({ rotation, settings, viewBox = "0 0 1086 1448", inFront = false, original = false }) {
  const reducedMotion = useReducedMotion();
  const targetRotation = rotation + (settings ? 0 : defaultWheelRotation);
  const angle = useMotionValue(targetRotation);
  useEffect(() => {
    const turn = animate(angle, targetRotation, reducedMotion
      ? { duration: 0 }
      : { type: "spring", stiffness: 85, damping: 13, mass: 1.3 });
    return () => turn.stop();
  }, [angle, targetRotation, reducedMotion]);

  return (
    <svg className="character-art" viewBox={viewBox} role="img"
      aria-label="Mahoraga with a turning eight-handled adaptation wheel">
      <defs>
        <clipPath id="mahoraga-foreground"><path d={foreground} /></clipPath>
        <clipPath id="wheel-orb"><circle r="28" /></clipPath>
        <clipPath id="wheel-hub"><circle r="35" /></clipPath>
      </defs>
      {!original && !inFront && <WheelPlane angle={angle} settings={settings} />}
      <image href="/mahoraga-transparent.png" width="1086" height="1448"
        clipPath={original ? undefined : "url(#mahoraga-foreground)"} />
      {!original && inFront && <WheelPlane angle={angle} settings={settings} />}
    </svg>
  );
}
