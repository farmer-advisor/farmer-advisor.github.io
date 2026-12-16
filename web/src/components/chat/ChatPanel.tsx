import { MessageCircle, RotateCcw, X } from 'lucide-react';
import { useState, type FormEvent } from 'react';

const IDEAS = ['Will it rain here this week?', 'Should I irrigate today?', 'What if I wait two days?'];

/** Interface only. Connect `send` to a chat endpoint that calls the same tools as the web API. */
export function ChatPanel() {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState('');
  const [log, setLog] = useState<string[]>([]);
  const send = (message: string) => {
    if (!message.trim()) return;
    setLog((l) => [...l, message.trim(), 'No assistant is connected to this starter yet. See spec/features/24-chat.md.']);
    setText('');
  };
  if (!open) return <button type="button" className="btn primary chat-btn" onClick={() => setOpen(true)}><MessageCircle size={18} />Ask</button>;
  return (
    <aside className="chat" aria-label="Chat" onKeyDown={(e) => e.key === 'Escape' && setOpen(false)}>
      <div className="row between"><h2>Ask about a field</h2><div className="row">
        <button type="button" className="btn icon" aria-label="Start a new chat" onClick={() => setLog([])}><RotateCcw size={18} /></button>
        <button type="button" className="btn icon" aria-label="Close chat" onClick={() => setOpen(false)}><X size={18} /></button></div></div>
      <div className="log" aria-live="polite">
        {log.length ? log.map((m, i) => <p key={i}>{m}</p>) : IDEAS.map((q) => <button key={q} type="button" className="btn" onClick={() => send(q)}>{q}</button>)}
      </div>
      <form className="row" onSubmit={(e: FormEvent) => { e.preventDefault(); send(text); }}>
        <label className="field" style={{ flex: 1 }}><span className="sr-only">Your question</span>
          <input autoFocus value={text} onChange={(e) => setText(e.target.value)} placeholder="Your question" /></label>
        <button className="btn primary" disabled={!text.trim()}>Send</button>
      </form>
    </aside>
  );
}
