public async Task<CaseDetails> GetCaseDetails(
    ClaimsPrincipal user,
    string caseId)
{
    var authorized =
        await authorizationService.AuthorizeAsync(
            user,
            caseId,
            "ReadCase"
        );

    if (!authorized.Succeeded)
    {
        throw new UnauthorizedAccessException();
    }

    return await repository.GetCaseDetails(caseId);
}

builder.Services.AddHttpClient(
    "local-ai",
    client =>
    {
        client.BaseAddress =
            new Uri("http://ollama:11434");

        client.Timeout =
            TimeSpan.FromSeconds(60);
    }
);

builder.Services.AddHttpClient(
    "cloud-ai",
    client =>
    {
        client.BaseAddress =
            new Uri("https://api.openai.com/v1/");
    }
);
