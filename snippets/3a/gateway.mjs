import express from 'express';
import PQueue from 'p-queue';

const app = express();

app.use(express.json({ limit: '32kb' }));

const queue = new PQueue({
  concurrency: 4
});

app.post('/chat', async (req, res) => {
  const prompt = req.body?.prompt;

  if (
    typeof prompt !== 'string' ||
    prompt.length > 8000
  ) {
    return res.sendStatus(400);
  }

  if (queue.size >= 16) {
    res.set('Retry-After', '5');
    return res.sendStatus(429);
  }

  try {
    const result = await queue.add(async () => {
      const response = await fetch(
        'http://localhost:11434/api/chat',
        {
          method: 'POST',
          signal: AbortSignal.timeout(30000),
          headers: {
            'Content-Type': 'application/json'
          },
          body: JSON.stringify({
            model: 'qwen2.5:1.5b',
            messages: [
              { role: 'user', content: prompt }
            ],
            stream: false,
            options: {
              num_ctx: 4096,
              num_predict: 256
            }
          })
        }
      );

      if (!response.ok) {
        throw new Error('Inference failed');
      }

      return response.json();
    });

    res.json({
      answer: result.message.content
    });

  } catch {
    res.sendStatus(503);
  }
});

app.listen(3000, '127.0.0.1');
