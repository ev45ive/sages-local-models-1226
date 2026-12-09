import OpenAI from 'openai';

const cloud = new OpenAI({
  apiKey: process.env.CLOUD_API_KEY!,
  baseURL: 'https://api.openai.com/v1',
  timeout: 30_000,
  maxRetries: 0
});

const transport = async (request: CloudRequest) => {
  const response =
    await cloud.chat.completions.create({
      ...request,
      model: process.env.CLOUD_MODEL!
    });

  return response.choices[0].message.content ?? '';
};
