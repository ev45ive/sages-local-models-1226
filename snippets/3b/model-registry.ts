import OpenAI from 'openai';

const local = new OpenAI({
  baseURL: 'http://localhost:11434/v1',
  apiKey: 'ollama',
  maxRetries: 0,
});

export const registry = {
  classify: {
    client: local,
    model: 'qwen3:4b',
    temperature: 0,
    max_tokens: 1024
  },

  anonymize: {
    client: local,
    model: 'qwen3:4b',
    temperature: 0,
    max_tokens: 2048
  },

  chat: {
    client: local,
    model: 'qwen3:4b',
    temperature: 0.3,
    max_tokens: 2048
  }
};

export function getModel(
  task: keyof typeof registry
) {
  return registry[task];
}
