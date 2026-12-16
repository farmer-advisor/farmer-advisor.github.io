function save(name: string, type: string, content: string) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const link = Object.assign(document.createElement('a'), { href: url, download: name });
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const cell = (v: unknown) => {
  const s = v == null ? '' : String(v);
  return /[",\n]/.test(s) ? `"${s.replaceAll('"', '""')}"` : s;
};

export const saveJson = (name: string, data: unknown) => save(name, 'application/json', JSON.stringify(data, null, 2));
export const saveCsv = (name: string, header: string[], rows: unknown[][]) =>
  save(name, 'text/csv', [header, ...rows].map((r) => r.map(cell).join(',')).join('\r\n'));
