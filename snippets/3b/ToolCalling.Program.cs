using Microsoft.Extensions.AI;
using OllamaSharp;
using System.ComponentModel;

IChatClient client =
    new ChatClientBuilder(
        new OllamaApiClient(
            new Uri("http://localhost:11434"),
            "qwen3:4b"
        )
    )
    .UseFunctionInvocation()
    .Build();

var options = new ChatOptions
{
    Tools =
    [
        AIFunctionFactory.Create(
            GetStatistics,
            "get_statistics"
        )
    ]
};

var response = await client.GetResponseAsync(
    "Ile spraw zamknęliśmy w listopadzie 2026?",
    options
);

Console.WriteLine(response.Text);

[Description("Pobiera statystyki spraw dla miesiąca")]
static object GetStatistics(
    [Description("Miesiąc w formacie YYYY-MM")]
    string month)
{
    return month switch
    {
        "2026-10" => new { Closed = 210 },
        "2026-11" => new { Closed = 280 },
        _ => throw new ArgumentException(
            "Unsupported month"
        )
    };
}
