import OpenAI from 'openai';

export const model =
  process.env.LLM_MODEL ?? 'qwen3:4b';

export const llm = new OpenAI({
  baseURL:
    process.env.LLM_URL ??
    'http://localhost:11434/v1',

  apiKey:
    process.env.LLM_API_KEY ?? 'ollama',

  timeout: 60_000,
  maxRetries: 0,
});
