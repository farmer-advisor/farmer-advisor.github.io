/**
 * Original panorama for the home page opening: a Finnish field at the edge of a spruce forest and a
 * lake, under a low summer sun. Drawn in code (no photo, no licensed art). Colours are fixed daylight
 * colours, so it looks the same in light and dark themes. Purely decorative: aria-hidden.
 */

/** Small deterministic generator, so the forest is the same on every render and in every browser. */
function seeded(seed: number) {
  let s = seed;
  return () => { s = (s * 16807) % 2147483647; return s / 2147483647; };
}

/** A row of spruces standing on `base`, as one path of tiered triangles. */
function spruceRow(seed: number, base: number, from: number, to: number, minH: number, maxH: number, step: number) {
  const rnd = seeded(seed);
  let d = '';
  for (let x = from; x < to; x += step * (0.6 + rnd() * 0.8)) {
    const h = minH + rnd() * (maxH - minH), w = h * (0.32 + rnd() * 0.08), top = base - h;
    // three tiers, each a little wider than the one above
    for (let k = 0; k < 3; k++) {
      const t = top + (h * k) / 3.4, b = top + (h * (k + 1.6)) / 3.4, half = (w / 2) * ((k + 1.4) / 3.4);
      d += `M${x.toFixed(1)} ${t.toFixed(1)}L${(x - half).toFixed(1)} ${Math.min(b, base).toFixed(1)}L${(x + half).toFixed(1)} ${Math.min(b, base).toFixed(1)}Z`;
    }
    d += `M${(x - 1.2).toFixed(1)} ${base - h * 0.1}h2.4V${base}h-2.4Z`;
  }
  return d;
}

export function Landscape() {
  const furrows = Array.from({ length: 29 }, (_, i) => -1400 + i * 140);
  return (
    <svg className="landscape" viewBox="0 0 1600 900" preserveAspectRatio="xMidYMax slice" aria-hidden focusable="false">
      <defs>
        <linearGradient id="ls-sky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#0c1c26" /><stop offset=".42" stopColor="#21404f" />
          <stop offset=".64" stopColor="#6f8b8a" /><stop offset=".74" stopColor="#d9bf86" /><stop offset=".78" stopColor="#f1d79b" />
        </linearGradient>
        <linearGradient id="ls-lake" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#b9b69a" /><stop offset="1" stopColor="#4f6b70" /></linearGradient>
        <linearGradient id="ls-field" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#6c8a3c" /><stop offset=".5" stopColor="#4c6f2a" /><stop offset="1" stopColor="#2c4718" /></linearGradient>
        <linearGradient id="ls-barley" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#e2c27a" /><stop offset="1" stopColor="#9c7a34" /></linearGradient>
        <clipPath id="ls-field-clip"><path d="M0 724 L1600 712 V900 H0Z" /></clipPath>
      </defs>
      <rect width="1600" height="900" fill="url(#ls-sky)" />
      <circle cx="930" cy="662" r="42" fill="#f8e3ac" />
      {/* far hills */}
      <path d="M0 668 C180 640 320 652 470 640 S760 630 900 646 S1220 634 1380 650 S1560 646 1600 640 V700 H0Z" fill="#4d6670" />
      <path d={spruceRow(7, 684, 0, 1600, 18, 34, 13)} fill="#2a4444" />
      {/* lake with the sun's reflection */}
      <path d="M360 684 H1240 V716 H320Z" fill="url(#ls-lake)" />
      <g stroke="#f6dc9f" strokeLinecap="round" strokeWidth="3" opacity=".85">
        <line x1="900" x2="960" y1="690" y2="690" /><line x1="910" x2="950" y1="697" y2="697" /><line x1="918" x2="942" y1="704" y2="704" /><line x1="924" x2="936" y1="710" y2="710" />
      </g>
      {/* near forest, left and right */}
      <path d={spruceRow(19, 722, -20, 420, 34, 78, 18)} fill="#132a22" />
      <path d={spruceRow(43, 714, 1180, 1620, 70, 150, 22)} fill="#132a22" />
      {/* field rows running to the forest edge */}
      <path d="M0 724 L1600 712 V900 H0Z" fill="url(#ls-field)" />
      <g clipPath="url(#ls-field-clip)" stroke="#86a552" strokeOpacity=".35" strokeWidth="2">
        {furrows.map((x) => <line key={x} x1={800 + x * 0.08} y1="716" x2={800 + x * 1.3} y2="900" />)}
      </g>
      {/* barley in the foreground, right */}
      <g stroke="url(#ls-barley)" strokeWidth="3" strokeLinecap="round">
        {Array.from({ length: 34 }, (_, i) => {
          const x = 1120 + i * 15 + (i % 3) * 4, top = 800 + (i % 5) * 9;
          return <path key={i} d={`M${x} 905 Q${x + 4} ${top + 40} ${x + 10} ${top}`} fill="none" />;
        })}
      </g>
      <g fill="#e6c983">
        {Array.from({ length: 34 }, (_, i) => {
          const x = 1130 + i * 15 + (i % 3) * 4, top = 800 + (i % 5) * 9;
          return <ellipse key={i} cx={x} cy={top - 8} rx="4" ry="12" transform={`rotate(18 ${x} ${top - 8})`} />;
        })}
      </g>
    </svg>
  );
}
