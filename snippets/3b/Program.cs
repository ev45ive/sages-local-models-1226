using Microsoft.Extensions.AI;
using OllamaSharp;

IChatClient client = new OllamaApiClient(
    new Uri("http://localhost:11434"),
    "qwen3:4b"
);

var response = await client.GetResponseAsync(
    "Czym jest RAG? /no_think"
);

Console.WriteLine(response.Text);
