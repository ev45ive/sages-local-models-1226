public record Classification(
    string Category,
    bool ContainsPersonalData,
    string Explanation
);

var response =
    await client.GetResponseAsync<Classification>(
        "Sklasyfikuj zapytanie: Ile spraw zamknięto?"
    );

Classification result = response.Result;
