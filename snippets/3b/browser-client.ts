const response = await fetch('/chat/stream', {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json'
  },
  body: JSON.stringify({
    prompt: 'Czym jest RAG?'
  })
});

if (!response.ok || !response.body) {
  throw new Error('Chat failed');
}

const reader = response.body
  .pipeThrough(new TextDecoderStream())
  .getReader();

let answer = '';

while (true) {
  const { done, value } = await reader.read();

  if (done) break;

  answer += value;
  render(answer);
}
