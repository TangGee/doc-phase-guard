// Keep human requests distinct from hook, tool, and compaction context.
export function initialState() {
  return { requestId: '', answerId: '', answer: '', plan: false, compactSeq: -1 };
}

export function foldEvent(state, event) {
  if (event.type === 'plan/mode') return { ...state, plan: event.data.active };
  if (event.type === 'compaction/end') return { ...state, compactSeq: event.seq };
  if (event.type === 'user/message' && event.data.source?.kind === 'user') {
    return { ...state, requestId: String(event.seq), answerId: '', answer: '' };
  }
  if (event.type !== 'assistant/message') return state;
  const message = event.data.message;
  if (event.data.interrupted || message?.source?.kind !== 'model') {
    return { ...state, answerId: '', answer: '' };
  }
  const answer = message.content
    .filter(block => block.type === 'text')
    .map(block => block.text).join('\n');
  return { ...state, answerId: String(event.seq), answer };
}
