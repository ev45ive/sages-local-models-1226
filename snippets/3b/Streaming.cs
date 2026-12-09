await foreach (
    var update in client.GetStreamingResponseAsync(
        "Wyjaśnij czym jest RAG."
    )
)
{
    Console.Write(update.Text);
}
