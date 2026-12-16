interface Props<T extends string> { label: string; value: T; options: { value: T; label: string }[]; onChange: (v: T) => void }

export function Segmented<T extends string>({ label, value, options, onChange }: Props<T>) {
  const move = (step: number) => {
    const i = options.findIndex((o) => o.value === value);
    onChange(options[(i + step + options.length) % options.length].value);
  };
  return (
    <div className="segmented" role="radiogroup" aria-label={label}
      onKeyDown={(e) => {
        const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
        if (!step) return;
        e.preventDefault();
        move(step);
        const buttons = e.currentTarget.querySelectorAll('button');
        const i = options.findIndex((o) => o.value === value);
        buttons[(i + step + options.length) % options.length].focus();
      }}>
      {options.map((o) => (
        <button key={o.value} type="button" role="radio" aria-checked={o.value === value} tabIndex={o.value === value ? 0 : -1}
          onClick={() => onChange(o.value)}>{o.label}</button>
      ))}
    </div>
  );
}
