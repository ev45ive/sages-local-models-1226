import express from 'express';
import { llm, model } from './llm.js';

const app = express();

app.use(express.json({ limit: '32kb' }));

app.post('/chat/stream', async (req, res) => {
  const prompt = req.body?.prompt;

  if (typeof prompt !== 'string') {
    return res.sendStatus(400);
  }

  const controller = new AbortController();

  res.on('close', () => controller.abort());

  try {
    const stream =
      await llm.chat.completions.create({
        model,
        messages: [{
          role: 'user',
          content: prompt
        }],
        stream: true,
        max_tokens: 1024,
      }, {
        signal: controller.signal
      });

    res.setHeader(
      'Content-Type',
      'text/plain; charset=utf-8'
    );

    res.setHeader('Cache-Control', 'no-store');
    res.flushHeaders();

    for await (const chunk of stream) {
      res.write(
        chunk.choices[0]?.delta.content ?? ''
      );
    }

    res.end();

  } catch {
    if (!res.headersSent) {
      res.sendStatus(502);
    } else {
      res.destroy();
    }
  }
});

app.listen(3001, '127.0.0.1');
