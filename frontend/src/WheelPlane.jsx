import { useState } from "react";
import { useMotionValueEvent } from "framer-motion";
import { defaultWheelSettings } from "./wheelSettings";
import { wheelGeometry } from "./wheelGeometry";

const samples = [[550,32],[683,78],[417,78]];
const hubArtworkScale = .91;

export default function WheelPlane({ angle, settings = defaultWheelSettings }) {
  const [rotation, setRotation] = useState(() => angle.get());
  useMotionValueEvent(angle, "change", setRotation);
  const elements = wheelGeometry(settings, rotation);
  return <g className="adaptation-wheel" transform={`translate(${settings.x} ${settings.y})`}>
    {elements.map(part => {
      if (part.kind === "orb" || part.kind === "hub") {
        const hub = part.kind === "hub";
        const [sx,sy] = hub ? [550,184] : samples[part.index % samples.length];
        const scale = hub ? part.scale / hubArtworkScale : part.scale;
        return <g key={part.key} className={hub ? "wheel-centre" : "wheel-handle"}
          data-depth={part.depth.toFixed(2)}
          transform={`translate(${part.x} ${part.y}) scale(${scale})`}>
          <g clipPath={hub ? "url(#wheel-hub)" : "url(#wheel-orb)"}>
            <image href="/mahoraga-transparent.png" x={-sx} y={-sy} width="1086" height="1448" />
            {!hub && <circle r="28" fill="#201621" opacity={part.shade} />}
          </g>
        </g>;
      }
      const gold = part.near >= .5 ? "#b99a62" : "#957748";
      return <g key={part.key} className={`wheel-${part.kind}`} data-depth={part.depth.toFixed(2)}>
        <path d={part.path} fill={gold} stroke={gold} strokeWidth=".45" />
        <path className="wheel-patina" d={part.patina[0]} fill="#251c16" opacity=".9" />
        <path className="wheel-patina" d={part.patina[1]} fill="#594125" opacity=".85" />
        <path d={part.edges} fill="none" stroke="#57412a" strokeWidth=".6" />
      </g>;
    })}
  </g>;
}
