import OpenAI from 'openai';

export const local = new OpenAI({
  baseURL: 'http://127.0.0.1:11434/v1',
  apiKey: 'ollama',
  timeout: 60_000,
  maxRetries: 0
});
